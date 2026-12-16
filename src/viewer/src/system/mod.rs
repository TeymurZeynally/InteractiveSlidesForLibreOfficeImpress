//! The web view of the system: without a window for the show and pictures, inside a window for `slide-viewer open`.
//! `ADDRESS`, `run`, `Sender`, `View` and `WindowView` are the same for all systems.

use serde::Deserialize;
use std::time::Duration;

#[cfg_attr(windows, path = "windows/mod.rs")]
#[cfg_attr(target_os = "linux", path = "linux/mod.rs")]
mod current;
pub use current::*;

pub enum Event {
    /// Message of the page
    Page(String),
    /// New picture
    Changed,
    /// Line of the standard input
    Line(String),
    /// The standard input is over
    End,
    /// See `Sender::later`
    Time,
}

#[derive(Deserialize, Clone, Copy, PartialEq)]
#[serde(rename_all = "lowercase")]
pub enum Mouse {
    Press,
    Move,
    Release,
}

impl Sender {
    pub fn later(&self, time: Duration) {
        let sender = self.clone();
        std::thread::spawn(move || {
            std::thread::sleep(time);
            sender.send(Event::Time)
        });
    }
}
