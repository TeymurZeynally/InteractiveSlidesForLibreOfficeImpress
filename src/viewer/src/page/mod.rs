//! What the web view shows: the stage, which is our page, the HTML of the objects and the pictures of the slide.
//!
//! HTML from a document is somebody else's code. Its scripts run, but the network, files, new windows and downloads are
//! closed for it. It has the same origin as the stage, otherwise WebKit draws it at half the speed. So it can reach the
//! stage and make documents there, and the limits must hold for all of them, not only for the HTML:
//! - every answer has a policy. The engine applies it also to the documents that are made from this one;
//! - the web view has no way to the network and refuses windows, downloads and other addresses, see `system`.
//!
//! tests/viewer/isolation.py tries to get around this.

pub mod mark;
pub mod slide;

use crate::system::ADDRESS;
use slide::Slide;
use std::{
    borrow::Cow,
    path::Path,
    sync::{Arc, Mutex},
};

const PAGE: &str = include_str!("page.html");
const STAGE: &str = include_str!("stage.js");
const BRIDGE: &str = include_str!("bridge.js");

/// `sandbox` without `allow-popups`, `allow-downloads`, `allow-forms` and `allow-top-navigation`
const STAGE_POLICY: &str = "default-src 'none'; script-src slide://localhost/stage.js http://slide.localhost/stage.js; \
    style-src 'unsafe-inline'; img-src slide: http://slide.localhost; frame-src slide: http://slide.localhost; \
    form-action 'none'; base-uri 'none'; sandbox allow-scripts allow-same-origin";
const HTML_POLICY: &str = "default-src 'none'; script-src 'unsafe-inline' 'unsafe-eval' data: blob:; \
    style-src 'unsafe-inline' data:; img-src data: blob:; font-src data:; media-src data: blob:; worker-src data: blob:; \
    form-action 'none'; base-uri 'none'; sandbox allow-scripts allow-same-origin";
/// For everything that is not a document. A frame with it has no scripts and no common origin with the stage
const NO_DOCUMENT: &str = "default-src 'none'; sandbox";

/// Address of a proxy that does not exist: nothing listens on this port of the computer itself
pub const NO_PROXY: &str = "http://127.0.0.1:1";

pub struct Answer {
    pub status: u16,
    pub mime: &'static str,
    pub body: Cow<'static, [u8]>,
    policy: &'static str,
}

impl Answer {
    pub fn headers(&self) -> [(&'static str, &'static str); 5] {
        [
            ("Content-Type", self.mime),
            ("Content-Security-Policy", self.policy),
            ("X-Content-Type-Options", "nosniff"),
            ("X-DNS-Prefetch-Control", "off"),
            ("Cache-Control", "no-store"),
        ]
    }
}

/// The slide that the page shows now
#[derive(Clone, Default)]
pub struct Page(Arc<Mutex<Slide>>);

impl Page {
    /// Returns the script that shows the slide
    pub fn load(&self, slide: Slide) -> String {
        let script = format!("stage.load({})", serde_json::to_string(&slide).unwrap());
        *self.0.lock().unwrap() = slide;
        script
    }

    /// Changes the slide without loading it again
    pub fn slide(&self) -> std::sync::MutexGuard<'_, Slide> {
        self.0.lock().unwrap()
    }

    /// `path` is the address without `system::ADDRESS`
    pub fn respond(&self, path: &str) -> Answer {
        let path = path.split(['?', '#']).next().unwrap_or("");
        let mut parts = path.trim_matches('/').split('/');
        let slide = self.slide();
        let kind = parts.next().unwrap_or("");
        let current = parts.next().and_then(|id| id.parse().ok()) == Some(slide.id);
        let object = parts.next().and_then(|i| i.parse::<usize>().ok());
        let picture = |path: &Path, mime| Some((std::fs::read(path).ok()?, mime, NO_DOCUMENT));
        let found = match kind {
            "" => return Answer { status: 200, mime: "text/html", body: PAGE.as_bytes().into(), policy: STAGE_POLICY },
            "stage.js" => return Answer { status: 200, mime: "text/javascript", body: STAGE.as_bytes().into(), policy: NO_DOCUMENT },
            "object" if current => object.and_then(|i| slide.objects.get(i)).map(|o| (o.html.to_vec(), "text/html", HTML_POLICY)),
            "background" if current => slide.background.as_ref().and_then(|b| picture(&b.png, "image/png")),
            "cover" if current => slide.cover.as_ref().and_then(|bmp| picture(bmp, "image/bmp")),
            _ => None,
        };
        match found {
            Some((data, mime, policy)) => Answer { status: 200, mime, body: data.into(), policy },
            None => Answer { status: 404, mime: "text/plain", body: Cow::Borrowed(b""), policy: NO_DOCUMENT },
        }
    }
}

/// Runs in every document before its own scripts. `post` is the function of the web view that gives a text to the program
pub fn script(post: &str) -> String {
    format!("{NO_WEBRTC}\nif (window === top) window.ipc = {{ postMessage: text => {post}(text) }};\n{BRIDGE}")
}

/// Policies do not cover WebRTC, and it sends packets past a proxy. The web view closes it too, see `system`
const NO_WEBRTC: &str = "delete window.RTCPeerConnection; delete window.webkitRTCPeerConnection;";

/// Addresses that documents may open, in frames too
pub fn allowed(url: &str) -> bool {
    url.starts_with(ADDRESS) || url.starts_with("about:")
}
