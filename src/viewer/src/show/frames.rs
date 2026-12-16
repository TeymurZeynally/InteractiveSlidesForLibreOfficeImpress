//! Frames in the memory that the program shares with LibreOffice.
//!
//! A frame is a BMP file, the only format that `XBitmap` takes. The memory has two places, so LibreOffice reads one
//! frame while the next one is drawn into the other. A place is free again after `ok`.

use crate::{page::mark, system::View, Failure};
use memmap2::MmapMut;
use std::path::Path;

const HEADER: usize = 54;
const PLACES: usize = 2;

/// The memory serves the whole show, every slide has frames of its own size
pub struct Frames {
    memory: MmapMut,
    width: usize,
    height: usize,
    /// Place for the next frame
    place: usize,
    /// Places that LibreOffice has not read yet
    unread: usize,
}

impl Frames {
    /// `file` is made by the extension, its size is known only there
    pub fn new(file: &Path) -> Result<Self, Failure> {
        let file = std::fs::File::options().read(true).write(true).open(file)?;
        // SAFETY: the file belongs to this show, LibreOffice reads a place only after it is reported
        let memory = unsafe { MmapMut::map_mut(&file)? };
        Ok(Self { memory, width: 0, height: 0, place: 0, unread: 0 })
    }

    /// Frames for the next slide
    pub fn start(&mut self, [width, height]: [usize; 2]) -> Result<(), Failure> {
        (self.width, self.height, self.place, self.unread) = (width, height, 0, 0);
        let (size, header) = (self.size(), self.header());
        if self.memory.len() < PLACES * size {
            return Err("the shared memory is too small".into());
        }
        for place in 0..PLACES {
            self.memory[place * size..][..HEADER].copy_from_slice(&header);
        }
        Ok(())
    }

    pub fn has_place(&self) -> bool {
        self.unread < PLACES
    }

    /// LibreOffice has read a frame
    pub fn release(&mut self) {
        self.unread = self.unread.saturating_sub(1);
    }

    /// Rows are padded to four bytes
    fn row(&self) -> usize {
        (self.width * 3).next_multiple_of(4)
    }

    fn size(&self) -> usize {
        HEADER + self.row() * self.height
    }

    /// BMP header: 24 bits per pixel, the bottom row is the first
    fn header(&self) -> [u8; HEADER] {
        let mut header = [0; HEADER];
        let mut put = |at: usize, value: u32| header[at..at + 4].copy_from_slice(&value.to_le_bytes());
        put(2, self.size() as u32);
        put(10, HEADER as u32);
        put(14, 40); // size of the second part of the header
        put(18, self.width as u32);
        put(22, self.height as u32);
        put(26, 1 | 24 << 16); // planes and bits per pixel
        put(34, (self.row() * self.height) as u32);
        header[..2].copy_from_slice(b"BM");
        header
    }

    /// Returns the place of the frame in the memory and what is in it. None if the page does not show this slide yet
    pub fn put(&mut self, view: &View, id: u64) -> Result<Option<(usize, mark::State)>, Failure> {
        let (width, height, row, size, place) = (self.width, self.height, self.row(), self.size(), self.place);
        let frame = &mut self.memory[place * size + HEADER..][..size - HEADER];
        let mut state = mark::State::Loading;
        view.pixels([width, height + 1], |pixels, stride| {
            state = mark::read(&pixels[height * stride..], id);
            if state == mark::State::Loading {
                return;
            }
            for (from, to) in pixels.chunks(stride).zip(frame.chunks_exact_mut(row).rev()) {
                for (from, to) in from.chunks_exact(4).zip(to.chunks_exact_mut(3)).take(width) {
                    to.copy_from_slice(&from[..3]);
                }
            }
        })?;
        if state == mark::State::Loading {
            return Ok(None);
        }
        self.place = (place + 1) % PLACES;
        self.unread += 1;
        Ok(Some((place, state)))
    }
}
