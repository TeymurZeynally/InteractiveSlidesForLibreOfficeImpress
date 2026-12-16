//! A slide with its interactive objects, as the extension describes it.

use serde::{de::Error, Deserialize, Deserializer, Serialize};
use std::{path::PathBuf, sync::Arc};

#[derive(Deserialize, Serialize, Clone, Default)]
pub struct Object {
    /// The extension gives the name of a file
    #[serde(skip_serializing, deserialize_with = "read")]
    pub html: Arc<[u8]>,
    /// Picture that LibreOffice shows in place of the object
    #[serde(skip_serializing, default)]
    pub preview: Option<PathBuf>,
    /// Left, top, width and height on the page in pixels, the whole page if it is not set
    pub rect: Option<[f64; 4]>,
    /// Width and height for the layout of the HTML, the result is stretched to `rect`
    pub layout: Option<[f64; 2]>,
}

fn read<'de, D: Deserializer<'de>>(path: D) -> Result<Arc<[u8]>, D::Error> {
    let path = PathBuf::deserialize(path)?;
    std::fs::read(&path).map(Into::into).map_err(|e| D::Error::custom(format!("{}: {e}", path.display())))
}

/// Objects of one slide
#[derive(Deserialize, Serialize, Clone)]
pub struct Slide {
    pub id: u64,
    /// Start from the last step: the presenter came back from the next slide
    pub last: bool,
    /// Language of the document as a BCP 47 tag, the HTML gets it in its address, see stage.js
    #[serde(default)]
    pub lang: String,
    /// Width and height of a frame in pixels
    #[serde(default)]
    pub size: Option<[f64; 2]>,
    #[serde(default)]
    pub background: Option<Background>,
    /// Copy of the screen for the first moment, see stage.js
    #[serde(skip)]
    pub cover: Option<PathBuf>,
    pub objects: Vec<Object>,
}

/// The slide under the page
#[derive(Deserialize, Serialize, Clone)]
pub struct Background {
    #[serde(skip_serializing, default)]
    pub png: PathBuf,
    /// Position of the page on the picture, in pixels
    pub x: f64,
    pub y: f64,
}

impl Default for Slide {
    fn default() -> Self {
        Self { id: 0, last: false, lang: String::new(), size: None, background: None, cover: None, objects: Vec::new() }
    }
}

impl Slide {
    /// `size`: width and height of the picture in pixels, and how many of them are in a CSS pixel
    pub fn single(html: Arc<[u8]>, size: Option<([usize; 2], f64)>, lang: &str) -> Slide {
        let (layout, rect) = size
            .map(|(size, zoom)| (size.map(|v| v as f64), zoom))
            .map(|([w, h], zoom)| ([w / zoom, h / zoom], [0.0, 0.0, w, h]))
            .unzip();
        let size = size.map(|(size, _)| size.map(|v| v as f64));
        Self { id: 1, size, lang: lang.into(), objects: vec![Object { html, rect, layout, ..Default::default() }], ..Default::default() }
    }
}

#[derive(Deserialize)]
pub struct PageEvent {
    pub event: String,
    #[serde(default)]
    pub id: Option<u64>,
}
