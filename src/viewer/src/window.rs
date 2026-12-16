//! Ordinary window: the author looks at the object outside the slide show.

use crate::{
    fail,
    page::{slide::PageEvent, slide::Slide, Page},
    system::WindowView,
};
use std::sync::Arc;
use tao::{
    dpi::LogicalSize,
    event::{Event, WindowEvent},
    event_loop::{ControlFlow, EventLoop, EventLoopBuilder},
    window::WindowBuilder,
};

fn event_loop() -> EventLoop<String> {
    let mut builder = EventLoopBuilder::<String>::with_user_event();
    #[cfg(target_os = "linux")]
    {
        use tao::platform::unix::EventLoopBuilderExtUnix;
        builder.with_app_id("interactive-slides-for-libreoffice-impress.viewer");
    }
    builder.build()
}

/// The window keeps the proportions of the page and leaves some place for its title and the panels of the desktop
fn size(events: &EventLoop<String>, ratio: f64) -> LogicalSize<f64> {
    let monitor = events.primary_monitor().or_else(|| events.available_monitors().next());
    let screen = monitor.map_or(LogicalSize::new(1400.0, 1000.0), |m| m.size().to_logical::<f64>(m.scale_factor()));
    let width = 1200f64.min(screen.width * 0.9).min(screen.height * 0.8 * ratio);
    LogicalSize::new(width, (width / ratio).max(200.0))
}

pub fn open(html: Arc<[u8]>, title: &str, ratio: f64, lang: &str) -> ! {
    let events = event_loop();
    let proxy = events.create_proxy();
    let window = WindowBuilder::new()
        .with_title(title)
        .with_inner_size(size(&events, ratio))
        .build(&events)
        .unwrap_or_else(|e| fail(e));
    let (page, lang) = (Page::default(), lang.to_owned());
    let view = WindowView::new(&window, &page, move |text| drop(proxy.send_event(text))).unwrap_or_else(|e| fail(e));
    events.run(move |event, _, flow| {
        *flow = ControlFlow::Wait;
        match event {
            Event::UserEvent(text) => match serde_json::from_str::<PageEvent>(&text).map(|e| e.event).as_deref() {
                Ok("ready") => {
                    view.run("document.body.style.background = '#fff'");
                    view.run(&page.load(Slide::single(html.clone(), None, &lang)));
                }
                Ok("loaded") => view.run("stage.paint()"),
                Ok("exit") => std::process::exit(0),
                _ => {}
            },
            Event::WindowEvent { event: WindowEvent::CloseRequested, .. } => std::process::exit(0),
            Event::WindowEvent { event: WindowEvent::Resized(_) | WindowEvent::Focused(true), .. } => view.fit(&window),
            _ => {}
        }
    })
}
