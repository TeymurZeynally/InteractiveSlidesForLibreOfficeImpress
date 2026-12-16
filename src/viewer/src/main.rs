//! Shows interactive HTML for the Impress extension.
//!
//! slide-viewer show FOLDER WIDTH HEIGHT                     frames for the slide show on a screen of this size, see show/
//! slide-viewer open TITLE RATIO [LANG] < HTML               ordinary window
//! slide-viewer snapshot WIDTH HEIGHT ZOOM [LANG] < HTML > PNG
//!                                                           size of the page in CSS pixels, the picture is ZOOM times larger
//! slide-viewer check                                        exit code 0 if the system web view works
//!
//! LANG is the language of the document, the HTML gets it in its address, see page/stage.js

#![cfg_attr(windows, windows_subsystem = "windows")]

mod page;
mod show;
mod snapshot;
mod system;
mod window;

use page::slide::Slide;
use std::{io::Read, sync::Arc};

type Failure = Box<dyn std::error::Error + Send + Sync>;

fn fail(error: impl std::fmt::Display) -> ! {
    eprintln!("{error}");
    std::process::exit(1)
}

fn input() -> Arc<[u8]> {
    let mut html = Vec::new();
    std::io::stdin().read_to_end(&mut html).unwrap_or_else(|e| fail(e));
    html.into()
}

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let number = |s: &str| s.parse::<f64>().unwrap_or_else(|_| fail(format!("not a number: {s}")));
    match args.iter().map(String::as_str).collect::<Vec<_>>()[..] {
        ["show", folder, width, height] => show::run(folder.into(), [width, height].map(|s| number(s) as i32)),
        ["open", title, ratio, ref lang @ ..] if lang.len() < 2 => {
            window::open(input(), title, number(ratio), lang.first().copied().unwrap_or(""))
        }
        ["snapshot", width, height, zoom, ref lang @ ..] if lang.len() < 2 => {
            let size = [width, height].map(|s| (number(s) * number(zoom)).round() as usize);
            let slide = Slide::single(input(), Some((size, number(zoom))), lang.first().copied().unwrap_or(""));
            snapshot::run(Some(slide), size)
        }
        ["check"] => snapshot::run(None, [100, 100]),
        _ => fail("usage: slide-viewer show FOLDER WIDTH HEIGHT | open TITLE RATIO [LANG] < HTML | snapshot WIDTH HEIGHT ZOOM [LANG] < HTML > PNG | check"),
    }
}
