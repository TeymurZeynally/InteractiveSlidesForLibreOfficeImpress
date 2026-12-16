//! The slide show: draws the page without a window and gives ready frames to LibreOffice.
//!
//! The slide is the background of the page. A transparent page is no good here: in WebKit 2.54 everything
//! that does not move disappears from it.
//!
//! The extension gives an empty folder with the file `frames`, see frames.rs, and puts there everything that the show
//! needs. The program deletes the folder when its input ends: if LibreOffice has crashed, nobody else will do it.

mod align;
mod frames;

use crate::{
    fail,
    page::{mark, slide::PageEvent, slide::Slide, Page},
    system::{self, Event, Mouse, View},
    Failure,
};
use frames::Frames;
use serde::Deserialize;
use std::{
    cell::{Cell, RefCell},
    io::{BufRead, Write},
    path::{Path, PathBuf},
    thread::JoinHandle,
    time::Duration,
};

#[derive(Deserialize)]
#[serde(tag = "command", rename_all = "lowercase")]
enum Command {
    Load(Slide),
    /// Start with this picture instead of the HTML
    Cover { bmp: PathBuf },
    /// Turn the picture into the HTML
    Uncover,
    Unload,
    Ok,
    Next,
    Prev,
    Mouse { kind: Mouse, x: f64, y: f64 },
}

struct Show {
    page: Page,
    frames: RefCell<Option<Frames>>,
    /// Commands that came before the page was ready, then None
    early: RefCell<Option<Vec<Command>>>,
    /// The slide on the page
    id: Cell<Option<u64>>,
    /// The page has changed since the last frame
    dirty: Cell<bool>,
    /// What LibreOffice should have drawn under the page, see align.rs
    expected: RefCell<Option<JoinHandle<Result<align::Gray, Failure>>>>,
}

/// The page is as large as the screen of the show, with a row for the mark. A frame is its upper left part
pub fn run(folder: PathBuf, [width, height]: [i32; 2]) -> ! {
    let show = Show {
        page: Page::default(),
        frames: Some(Frames::new(&folder.join("frames")).unwrap_or_else(|e| fail(e))).into(),
        early: RefCell::new(Some(Vec::new())),
        id: Cell::default(),
        dirty: Cell::default(),
        expected: RefCell::default(),
    };
    let page = show.page.clone();
    let start = |sender: system::Sender| {
        std::thread::spawn(move || {
            std::io::stdin().lock().lines().map_while(Result::ok).for_each(|line| sender.send(Event::Line(line)));
            sender.send(Event::End);
            // If the page does not let the program end
            std::thread::sleep(Duration::from_secs(3));
            std::process::exit(0)
        });
    };
    system::run(&page, [width, height + 1], false, start, move |view, event| match event {
        Event::Line(line) => match serde_json::from_str(&line) {
            Ok(command) => match &mut *show.early.borrow_mut() {
                Some(early) => early.push(command),
                None => show.on_command(view, command),
            },
            Err(e) => eprintln!("{e}: {line}"),
        },
        Event::Page(text) => show.on_page(view, &text),
        Event::Changed => {
            show.dirty.set(true);
            show.draw(view);
        }
        Event::End => {
            show.frames.take(); // Windows does not delete a file in use
            remove(&folder);
            std::process::exit(0)
        }
        Event::Time => {}
    })
}

/// Everything that can be deleted: LibreOffice may still use something, then it deletes the rest itself
fn remove(folder: &Path) {
    for entry in std::fs::read_dir(folder).into_iter().flatten().flatten() {
        let path = entry.path();
        let _ = if path.is_dir() { std::fs::remove_dir_all(path) } else { std::fs::remove_file(path) };
    }
    let _ = std::fs::remove_dir(folder);
}

fn report(line: serde_json::Value) {
    let mut out = std::io::stdout().lock();
    // The extension is gone, nobody to show slides for
    if writeln!(out, "{line}").and_then(|_| out.flush()).is_err() {
        std::process::exit(0);
    }
}

impl Show {
    fn on_command(&self, view: &View, command: Command) {
        match command {
            Command::Load(slide) => {
                let size = slide.size.unwrap_or_default().map(|v| v as usize);
                self.frames.borrow_mut().iter_mut().for_each(|f| f.start(size).unwrap_or_else(|e| fail(e)));
                self.id.set(Some(slide.id));
                let copy = slide.clone();
                self.expected.replace(Some(std::thread::spawn(move || align::expected_picture(&copy))));
                view.run(&self.page.load(slide));
            }
            Command::Cover { bmp } => {
                let expected = self.expected.take().and_then(|e| e.join().ok());
                let expected = expected.unwrap_or_else(|| Err("no picture to compare with".into()));
                let mut slide = self.page.slide();
                let places = align::places(&slide, expected, &bmp);
                slide.cover = Some(bmp);
                drop(slide);
                view.run(&format!("stage.cover({})", serde_json::json!(places)));
            }
            Command::Uncover => view.run("stage.uncover()"),
            Command::Unload => {
                self.id.set(None);
                view.run(&self.page.load(Slide::default()));
            }
            Command::Ok => {
                self.frames.borrow_mut().iter_mut().for_each(Frames::release);
                if self.dirty.get() { self.draw(view) }
            }
            Command::Next => view.run("stage.step(1)"),
            Command::Prev => view.run("stage.step(-1)"),
            Command::Mouse { kind, x, y } => view.mouse(kind, x, y),
        }
    }

    fn on_page(&self, view: &View, text: &str) {
        let Ok(PageEvent { event, id }) = serde_json::from_str(text) else { return };
        match event.as_str() {
            "ready" => self.early.take().into_iter().flatten().for_each(|c| self.on_command(view, c)),
            _ if id != self.id.get() => return,
            "loaded" => return view.run("stage.paint()"),
            "start" | "end" | "stepped" => {}
            _ => return,
        }
        report(serde_json::json!({ "event": event, "id": id }));
    }

    /// The next frame is prepared while LibreOffice draws the last one
    fn draw(&self, view: &View) {
        let mut frames = self.frames.borrow_mut();
        let Some((id, frames)) = self.id.get().zip(frames.as_mut().filter(|f| f.has_place())) else { return };
        self.dirty.set(false);
        let Some((place, state)) = frames.put(view, id).unwrap_or_else(|e| fail(e)) else { return };
        // `covered`: the frame begins with the copy of the screen
        report(serde_json::json!({ "event": "frame", "id": id, "place": place, "covered": state == mark::State::Covered }));
    }
}
