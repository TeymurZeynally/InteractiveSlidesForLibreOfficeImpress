//! The page without a window on Linux: WebKitGTK in an off-screen window of GTK.

mod web;

use super::{Event, Mouse};
use crate::{fail, page::Page, Failure};
use cairo::{Context, Format, ImageSurface};
use futures_channel::mpsc::UnboundedSender;
use gtk::{gdk, glib, glib::translate::ToGlibPtr, prelude::*};
use std::rc::Rc;
use tao::platform::unix::WindowExtUnix;
use webkit2gtk::{SnapshotOptions, SnapshotRegion, WebView, WebViewExt};

pub const ADDRESS: &str = "slide://localhost/";

pub struct View {
    window: gtk::OffscreenWindow,
    web: WebView,
}

/// Gives events to the page from any thread
#[derive(Clone)]
pub struct Sender(UnboundedSender<Event>);

impl Sender {
    pub fn send(&self, event: Event) {
        let _ = self.0.unbounded_send(event);
    }
}

/// `start` gets a sender before the first event. `transparent`: the page has no background of its own
pub fn run(page: &Page, [width, height]: [i32; 2], transparent: bool, start: impl FnOnce(Sender), on_event: impl Fn(&View, Event) + 'static) -> ! {
    // An off-screen window has no OpenGL on Wayland, WebKit must draw without it
    std::env::set_var("GDK_GL", "disable");
    gtk::init().unwrap_or_else(|e| fail(e));
    let window = gtk::OffscreenWindow::new();
    window.set_default_size(width, height);
    if let Some(visual) = GtkWindowExt::screen(&window).and_then(|s| s.rgba_visual()) {
        window.set_visual(Some(&visual));
    }
    window.set_app_paintable(true);
    let (sender, mut events) = futures_channel::mpsc::unbounded();
    let sender = Sender(sender);
    let messages = sender.clone();
    let web = web::web_view(page, transparent, move |text| messages.send(Event::Page(text)));
    window.add(&web);
    let view = Rc::new(View { window, web });
    let on_event = Rc::new(on_event);
    let (weak, on_change) = (Rc::downgrade(&view), on_event.clone());
    view.window.connect_damage_event(move |_, _| {
        if let Some(view) = weak.upgrade() {
            on_change(&view, Event::Changed)
        }
        false
    });
    view.window.show_all();
    start(sender);
    glib::spawn_future_local(async move {
        while let Ok(event) = events.recv().await {
            on_event(&view, event);
        }
    });
    gtk::main();
    std::process::exit(0)
}

impl View {
    pub fn run(&self, script: &str) {
        run_script(&self.web, script);
    }

    /// Gives the upper left part of the page: four bytes per pixel, blue is the first. The second number is the length of a row
    pub fn pixels(&self, [width, height]: [usize; 2], read: impl FnOnce(&[u8], usize)) -> Result<(), Failure> {
        let page = self.window.surface().ok_or("the window has no picture")?;
        let mut picture = ImageSurface::create(Format::Rgb24, width as i32, height as i32)?;
        let context = Context::new(&picture)?;
        context.set_source_surface(page, 0.0, 0.0)?;
        context.paint()?;
        drop(context);
        let row = picture.stride() as usize;
        read(&picture.data()?, row);
        Ok(())
    }

    /// The same with transparency, the colours are multiplied by it. The window is no good for this: in WebKit 2.54
    /// everything that does not move disappears from a transparent page
    pub fn snapshot(&self, [width, height]: [usize; 2], read: impl FnOnce(&[u8], usize) + 'static) {
        let options = SnapshotOptions::TRANSPARENT_BACKGROUND;
        self.web.snapshot(SnapshotRegion::Visible, options, gtk::gio::Cancellable::NONE, move |result| {
            let copy = || {
                let mut picture = ImageSurface::create(Format::ARgb32, width as i32, height as i32)?;
                let context = Context::new(&picture)?;
                context.set_source_surface(result?, 0.0, 0.0)?;
                context.paint()?;
                drop(context);
                let row = picture.stride() as usize;
                read(&picture.data()?, row);
                Ok::<_, Failure>(())
            };
            copy().unwrap_or_else(|e| fail(e));
        });
    }

    /// GTK has no safe way to create events, but giving them to a widget is a part of its interface
    pub fn mouse(&self, kind: Mouse, x: f64, y: f64) {
        let web = &self.web;
        let Some(window) = web.window() else { return };
        let Some(device) = web.display().default_seat().and_then(|s| s.pointer()) else { return };
        let time = (glib::monotonic_time() / 1000) as u32;
        // SAFETY: the fields match the type of the event, gdk_event_free releases the reference to the window
        unsafe {
            let event = gdk::ffi::gdk_event_new(match kind {
                Mouse::Press => gdk::ffi::GDK_BUTTON_PRESS,
                Mouse::Move => gdk::ffi::GDK_MOTION_NOTIFY,
                Mouse::Release => gdk::ffi::GDK_BUTTON_RELEASE,
            });
            let window = window.to_glib_full();
            let state = if kind == Mouse::Press { 0 } else { gdk::ffi::GDK_BUTTON1_MASK };
            if kind == Mouse::Move {
                let e = &mut (*event).motion;
                (e.window, e.time, e.x, e.y, e.x_root, e.y_root, e.state) = (window, time, x, y, x, y, state);
            } else {
                let e = &mut (*event).button;
                (e.window, e.time, e.x, e.y, e.x_root, e.y_root, e.state, e.button) = (window, time, x, y, x, y, state, 1);
            }
            gdk::ffi::gdk_event_set_device(event, device.to_glib_none().0);
            gtk::ffi::gtk_main_do_event(event);
            gdk::ffi::gdk_event_free(event);
        }
    }
}

fn run_script(web: &WebView, script: &str) {
    web.run_javascript(script, gtk::gio::Cancellable::NONE, |_| {});
}

/// The page inside an ordinary window
pub struct WindowView(WebView);

impl WindowView {
    pub fn new(window: &tao::window::Window, page: &Page, on_message: impl Fn(String) + 'static) -> Result<Self, Failure> {
        let web = web::web_view(page, true, on_message);
        window.default_vbox().ok_or("the window has no place for the page")?.pack_start(&web, true, true, 0);
        web.show_all();
        web.grab_focus();
        Ok(Self(web))
    }

    pub fn run(&self, script: &str) {
        run_script(&self.0, script);
    }

    /// GTK does it by itself
    pub fn fit(&self, _window: &tao::window::Window) {}
}
