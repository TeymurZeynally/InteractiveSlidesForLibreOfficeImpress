//! The page without a window on Windows: WebView2 draws into a visual, the capture gives its pictures.

mod capture;
mod web;

use super::{Event, Mouse};
use crate::{fail, page::Page, Failure};
use capture::Capture;
use std::sync::mpsc;
use tao::platform::windows::WindowExtWindows;
use webview2_com::Microsoft::Web::WebView2::Win32::*;
use windows::{
    core::{w, Interface, HSTRING},
    System::DispatcherQueueController,
    Win32::{
        Foundation::{HINSTANCE, HWND, LPARAM, POINT, RECT, WPARAM},
        System::{Com::*, LibraryLoader::GetModuleHandleW, WinRT::*},
        UI::{HiDpi::*, WindowsAndMessaging::*},
    },
    UI::Composition::Compositor,
};
use windows_numerics::Vector2;

pub const ADDRESS: &str = "http://slide.localhost/";

/// Everything here lives until the end of the program
pub struct View {
    web: ICoreWebView2,
    controller: ICoreWebView2CompositionController,
    capture: Capture,
    sender: Sender,
    _queue: DispatcherQueueController,
}

/// Gives events to the page from any thread
#[derive(Clone)]
pub struct Sender {
    events: mpsc::Sender<Event>,
    window: isize,
}

impl Sender {
    pub fn send(&self, event: Event) {
        let _ = self.events.send(event);
        self.wake();
    }

    fn wake(&self) {
        // SAFETY: the message has no data, only ends the waiting in `run`
        let _ = unsafe { PostMessageW(Some(HWND(self.window as _)), WM_NULL, WPARAM(0), LPARAM(0)) };
    }
}

/// `start` gets a sender before the first event. `transparent`: the page has no background of its own
pub fn run(page: &Page, size: [i32; 2], transparent: bool, start: impl FnOnce(Sender), on_event: impl Fn(&View, Event) + 'static) -> ! {
    let (sender, events) = mpsc::channel();
    // SAFETY: all calls are made in this thread, as the libraries demand
    unsafe {
        let view = View::new(page, size, transparent, sender).unwrap_or_else(|e| fail(e));
        start(view.sender.clone());
        let mut message = MSG::default();
        loop {
            events.try_iter().for_each(|event| on_event(&view, event));
            if view.capture.changed() {
                on_event(&view, Event::Changed);
            }
            if !GetMessageW(&mut message, None, 0, 0).as_bool() {
                std::process::exit(0)
            }
            DispatchMessageW(&message);
        }
    }
}

impl View {
    unsafe fn new(page: &Page, [width, height]: [i32; 2], transparent: bool, events: mpsc::Sender<Event>) -> Result<Self, Failure> {
        SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2)?;
        CoInitializeEx(None, COINIT_APARTMENTTHREADED).ok()?;
        let queue = CreateDispatcherQueueController(DispatcherQueueOptions {
            dwSize: size_of::<DispatcherQueueOptions>() as u32,
            threadType: DQTYPE_THREAD_CURRENT,
            apartmentType: DQTAT_COM_NONE,
        })?;
        let window = hidden_window(width, height)?;
        let sender = Sender { events, window: window.0 as isize };

        let visual = Compositor::new()?.CreateContainerVisual()?;
        visual.SetSize(Vector2 { X: width as f32, Y: height as f32 })?;
        let environment = web::environment()?;
        let composition = web::composition(&environment, window)?;
        let controller: ICoreWebView2Controller3 = composition.cast()?;
        controller.SetDefaultBackgroundColor(COREWEBVIEW2_COLOR { A: if transparent { 0 } else { 255 }, R: 0, G: 0, B: 0 })?;
        // A CSS pixel of our page is a pixel of the screen
        controller.SetShouldDetectMonitorScaleChanges(false)?;
        controller.SetRasterizationScale(1.0)?;
        controller.SetBounds(RECT { left: 0, top: 0, right: width, bottom: height })?;
        controller.SetIsVisible(true)?;
        let web = controller.CoreWebView2()?;
        let messages = sender.clone();
        web::limit(&environment, &web, page, move |text| messages.send(Event::Page(text)))?;
        composition.SetRootVisualTarget(&visual)?;

        let capture = Capture::new(&visual.cast()?, width, height)?;
        web.Navigate(&HSTRING::from(ADDRESS))?;
        Ok(Self { web, controller: composition, capture, sender, _queue: queue })
    }

    pub fn run(&self, script: &str) {
        web::run_script(&self.web, script);
    }

    /// Gives the upper left part of the page, see `Capture::pixels`
    pub fn pixels(&self, size: [usize; 2], read: impl FnOnce(&[u8], usize)) -> Result<(), Failure> {
        self.capture.pixels(size, read)
    }

    /// The same with transparency, the colours are multiplied by it
    pub fn snapshot(&self, size: [usize; 2], read: impl FnOnce(&[u8], usize) + 'static) {
        // The first picture may be late, then the program asks again
        self.pixels(size, read).unwrap_or_else(|e| eprintln!("{e}"))
    }

    pub fn mouse(&self, kind: Mouse, x: f64, y: f64) {
        let (kind, buttons) = match kind {
            Mouse::Press => (COREWEBVIEW2_MOUSE_EVENT_KIND_LEFT_BUTTON_DOWN, COREWEBVIEW2_MOUSE_EVENT_VIRTUAL_KEYS_LEFT_BUTTON),
            Mouse::Move => (COREWEBVIEW2_MOUSE_EVENT_KIND_MOVE, COREWEBVIEW2_MOUSE_EVENT_VIRTUAL_KEYS_LEFT_BUTTON),
            Mouse::Release => (COREWEBVIEW2_MOUSE_EVENT_KIND_LEFT_BUTTON_UP, COREWEBVIEW2_MOUSE_EVENT_VIRTUAL_KEYS_NONE),
        };
        let _ = unsafe { self.controller.SendMouseInput(kind, buttons, 0, POINT { x: x as i32, y: y as i32 }) };
    }
}

/// WebView2 needs a window even when it draws into a visual. It is never shown
unsafe fn hidden_window(width: i32, height: i32) -> Result<HWND, Failure> {
    unsafe extern "system" fn procedure(window: HWND, message: u32, w: WPARAM, l: LPARAM) -> windows::Win32::Foundation::LRESULT {
        DefWindowProcW(window, message, w, l)
    }
    let program: HINSTANCE = GetModuleHandleW(None)?.into();
    let class = w!("interactive-slides-for-libreoffice-impress");
    RegisterClassW(&WNDCLASSW { lpfnWndProc: Some(procedure), hInstance: program, lpszClassName: class, ..Default::default() });
    Ok(CreateWindowExW(WS_EX_NOACTIVATE, class, w!(""), WS_POPUP, 0, 0, width, height, None, None, Some(program), None)?)
}

/// The page inside an ordinary window
pub struct WindowView {
    web: ICoreWebView2,
    controller: ICoreWebView2Controller,
}

impl WindowView {
    pub fn new(window: &tao::window::Window, page: &Page, on_message: impl Fn(String) + 'static) -> Result<Self, Failure> {
        // SAFETY: all calls are made in the thread of the window, as the library demands
        unsafe {
            let environment = web::environment()?;
            let controller = web::controller(&environment, HWND(window.hwnd() as _))?;
            let web = controller.CoreWebView2()?;
            web::limit(&environment, &web, page, on_message)?;
            let view = Self { web, controller };
            view.fit(window);
            view.controller.SetIsVisible(true)?;
            view.web.Navigate(&HSTRING::from(ADDRESS))?;
            Ok(view)
        }
    }

    pub fn run(&self, script: &str) {
        web::run_script(&self.web, script);
    }

    /// The window has another size or the keys again
    pub fn fit(&self, window: &tao::window::Window) {
        let size = window.inner_size();
        unsafe {
            let _ = self.controller.SetBounds(RECT { left: 0, top: 0, right: size.width as i32, bottom: size.height as i32 });
            if window.is_focused() {
                let _ = self.controller.MoveFocus(COREWEBVIEW2_MOVE_FOCUS_REASON_PROGRAMMATIC);
            }
        }
    }
}
