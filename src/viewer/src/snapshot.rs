//! Picture of the first step, a PNG for the standard output.

use crate::{
    fail,
    page::{mark, slide::PageEvent, slide::Slide, Page},
    system::{self, Event, Sender},
};
use image::{ImageFormat, RgbaImage};
use std::{
    cell::OnceCell,
    io::{Cursor, Write},
    rc::Rc,
    time::Duration,
};

/// Without a slide only checks that the web view starts
pub fn run(slide: Option<Slide>, [width, height]: [usize; 2]) -> ! {
    std::thread::spawn(|| {
        std::thread::sleep(Duration::from_secs(20));
        fail("the page did not load in 20 seconds")
    });
    let page = Page::default();
    let (pages, sender) = (page.clone(), Rc::new(OnceCell::<Sender>::new()));
    let timer = sender.clone();
    let with_mark = [width, height + 1];
    let start = move |s| drop(sender.set(s));
    system::run(&page, with_mark.map(|v| v as i32), true, start, move |view, event| {
        let Some(slide) = slide.clone() else {
            return if matches!(event, Event::Page(_)) { std::process::exit(0) };
        };
        let later = |time| timer.get().expect("it is set before the first event").later(Duration::from_millis(time));
        match event {
            Event::Page(text) => match serde_json::from_str::<PageEvent>(&text).map(|e| e.event).unwrap_or_default().as_str() {
                "ready" => view.run(&pages.load(slide)),
                "loaded" => {
                    view.run("stage.paint()");
                    later(200);
                }
                _ => {}
            },
            Event::Time => {
                later(50);
                view.snapshot(with_mark, move |pixels, row| {
                    if mark::read(&pixels[height * row..], slide.id) == mark::State::Painted {
                        save([width, height], pixels, row)
                    }
                })
            }
            _ => {}
        }
    })
}

fn save([width, height]: [usize; 2], pixels: &[u8], row: usize) -> ! {
    let picture = RgbaImage::from_fn(width as u32, height as u32, |x, y| {
        let p = &pixels[y as usize * row + x as usize * 4..][..4];
        let alpha = p[3] as u32;
        let colour = |v: u8| if alpha == 0 { 0 } else { ((v as u32 * 255 + alpha / 2) / alpha).min(255) as u8 };
        image::Rgba([colour(p[2]), colour(p[1]), colour(p[0]), p[3]])
    });
    let mut png = Cursor::new(Vec::new());
    picture.write_to(&mut png, ImageFormat::Png).unwrap_or_else(|e| fail(e));
    std::io::stdout().write_all(png.get_ref()).unwrap_or_else(|e| fail(e));
    std::process::exit(0)
}
