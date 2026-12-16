//! The pixel that the page draws right under the frame. It tells what is in the picture: the web view draws
//! in other processes, so the page itself does not know when its changes reach the picture.

#[derive(Clone, Copy, PartialEq)]
pub enum State {
    /// The slide is still empty
    Loading,
    Painted,
    /// The page starts with the copy of the screen
    Covered,
}

/// `pixel` is blue, green and red. The last three bits of every colour hold the number, the others may be inexact
pub fn read(pixel: &[u8], id: u64) -> State {
    let value = pixel[..3].iter().rev().fold(0, |value, colour| value << 3 | (colour >> 5) as u64);
    match value % 4 {
        _ if value / 4 != id % 128 => State::Loading, // of another slide
        1 => State::Painted,
        2 => State::Covered,
        _ => State::Loading,
    }
}
