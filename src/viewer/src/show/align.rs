//! Finds where LibreOffice has drawn the previews.
//!
//! During a show every shape is drawn up to three pixels away from its exact place, each one in its own way.
//! The live HTML must take the place of the preview without a jump, so the copy of the screen is compared
//! with the picture that should be there (the method of Lucas and Kanade).

use crate::{page::slide::Slide, Failure};
use fast_image_resize::{FilterType, ResizeAlg, ResizeOptions, Resizer};
use image::{imageops, DynamicImage, RgbaImage};
use std::path::Path;

/// Left, top, width and height in pixels
type Rect = [f64; 4];

/// A larger shift means that something else is on the screen, for example the preview has not appeared yet
const LIMIT: f64 = 5.0;
/// A larger difference of brightness is not a shift but another shape over the preview
const OUTLIER: f32 = 20.0;
/// Only the pixels where the brightness changes at least by this much show a shift
const EDGE: f32 = 1.0;

/// Brightness at half the size: a shift of three pixels becomes small enough for the method
pub struct Gray {
    width: usize,
    height: usize,
    data: Vec<f32>,
}

/// Places of the objects on the screen
pub fn places(slide: &Slide, expected_picture: Result<Gray, Failure>, screen: &Path) -> Vec<Rect> {
    let expected: Vec<Rect> = slide.objects.iter().map(|o| o.rect.unwrap_or_default()).collect();
    let pictures = || Ok::<_, Failure>((expected_picture?, screen_picture(&std::fs::read(screen)?)?));
    match pictures() {
        Ok((from, to)) if (from.width, from.height) == (to.width, to.height) => {
            expected.iter().map(|rect| place(&from, &to, *rect).unwrap_or(*rect)).collect()
        }
        Ok(_) => expected,
        Err(e) => {
            eprintln!("{e}");
            expected
        }
    }
}

/// The slide and the previews in their exact places
pub fn expected_picture(slide: &Slide) -> Result<Gray, Failure> {
    let [width, height] = slide.size.ok_or("no size")?.map(|v| v as u32);
    let mut picture = RgbaImage::new(width, height);
    if let Some(b) = &slide.background {
        imageops::replace(&mut picture, &image::open(&b.png)?.into_rgba8(), -b.x as i64, -b.y as i64);
    }
    for object in &slide.objects {
        let (Some([x, y, w, h]), Some(preview)) = (object.rect, &object.preview) else { continue };
        let preview = DynamicImage::ImageRgba8(image::open(preview)?.into_rgba8());
        // Whole pixels of the picture and the part of the preview under them
        let (left, top) = (x.max(0.0).ceil(), y.max(0.0).ceil());
        let (right, bottom) = ((x + w).min(width as f64).floor(), (y + h).min(height as f64).floor());
        if right <= left || bottom <= top {
            continue;
        }
        let (zoom_x, zoom_y) = (preview.width() as f64 / w, preview.height() as f64 / h);
        let options = ResizeOptions::new()
            .resize_alg(ResizeAlg::Convolution(FilterType::Bilinear))
            .crop((left - x) * zoom_x, (top - y) * zoom_y, (right - left) * zoom_x, (bottom - top) * zoom_y);
        let mut part = DynamicImage::new_rgba8((right - left) as u32, (bottom - top) as u32);
        Resizer::new().resize(&preview, &mut part, &options)?;
        imageops::overlay(&mut picture, &part, left as i64, top as i64);
    }
    Ok(Gray::new(width as usize, height as usize, |x, y| &picture.as_raw()[(y * width as usize + x) * 4..][..3]))
}

/// BMP of LibreOffice: 24 bits per pixel, the bottom row is the first
fn screen_picture(bmp: &[u8]) -> Result<Gray, Failure> {
    let number = |at: usize| Some(u32::from_le_bytes(bmp.get(at..at + 4)?.try_into().ok()?) as usize);
    let (Some(start), Some(width), Some(height), Some(format)) = (number(10), number(18), number(22), number(28)) else {
        return Err("a broken copy of the screen".into());
    };
    let row = (width * 3).next_multiple_of(4);
    if format & 0xffff != 24 || bmp.len() < start.saturating_add(row.saturating_mul(height)) {
        return Err("an unknown format of the copy of the screen".into());
    }
    Ok(Gray::new(width, height, |x, y| &bmp[start + (height - 1 - y) * row + x * 3..][..3]))
}

impl Gray {
    fn new<'a>(width: usize, height: usize, pixel: impl Fn(usize, usize) -> &'a [u8]) -> Self {
        let sum = |x, y| pixel(x, y).iter().map(|&v| v as f32).sum::<f32>();
        let (w, h) = (width / 2, height / 2);
        let mut data = Vec::with_capacity(w * h);
        for y in 0..h {
            for x in 0..w {
                let (x, y) = (2 * x, 2 * y);
                data.push((sum(x, y) + sum(x + 1, y) + sum(x, y + 1) + sum(x + 1, y + 1)) / 12.0);
            }
        }
        let mut this = Self { width: w, height: h, data };
        for _ in 0..2 {
            this.blur(1);
            this.blur(w);
        }
        this
    }

    /// `step` is the distance to the next pixel in the direction of the blur
    fn blur(&mut self, step: usize) {
        let from = self.data.clone();
        for i in step..from.len().saturating_sub(step) {
            self.data[i] = (from[i - step] + 2.0 * from[i] + from[i + step]) / 4.0;
        }
    }

    fn at(&self, x: f64, y: f64) -> f32 {
        let (x, y) = (x.clamp(0.0, self.width as f64 - 1.001), y.clamp(0.0, self.height as f64 - 1.001));
        let (i, fx, fy) = (y as usize * self.width + x as usize, x.fract() as f32, y.fract() as f32);
        let d = &self.data;
        (d[i] * (1.0 - fx) + d[i + 1] * fx) * (1.0 - fy) + (d[i + self.width] * (1.0 - fx) + d[i + self.width + 1] * fx) * fy
    }
}

/// Looks for the shift of the middle and the stretch, along both axes. None if the preview is not recognised.
fn place(from: &Gray, to: &Gray, rect: Rect) -> Option<Rect> {
    let [x, y, w, h] = rect.map(|v| v / 2.0);
    let (left, right) = (x.max(2.0) as usize, (x + w).min(from.width as f64 - 3.0) as usize);
    let (top, bottom) = (y.max(2.0) as usize, (y + h).min(from.height as f64 - 3.0) as usize);
    if right < left + 16 || bottom < top + 16 {
        return None;
    }
    let edges: Vec<_> = (top..bottom)
        .flat_map(|py| (left..right).map(move |px| (px, py)))
        .filter(|&(px, py)| {
            let (i, d) = (py * from.width + px, &from.data);
            (d[i + 1] - d[i - 1]).abs() + (d[i + from.width] - d[i - from.width]).abs() > 2.0 * EDGE
        })
        .collect();
    let mut p = [0.0f64; 4];
    let mut first_error = None;
    for _ in 0..15 {
        let (mut a, mut b, mut error) = ([[0.0f64; 4]; 4], [0.0f64; 4], 0.0f64);
        for &(px, py) in &edges {
            let (u, v) = ((px as f64 - x - w / 2.0) / (w / 2.0), (py as f64 - y - h / 2.0) / (h / 2.0));
            let (fx, fy) = (px as f64 - p[0] - p[1] * u, py as f64 - p[2] - p[3] * v);
            let difference = to.data[py * to.width + px] - from.at(fx, fy);
            error += difference.abs().min(OUTLIER) as f64;
            let gx = (from.at(fx + 1.0, fy) - from.at(fx - 1.0, fy)) as f64 / 2.0;
            let gy = (from.at(fx, fy + 1.0) - from.at(fx, fy - 1.0)) as f64 / 2.0;
            let weight = 1.0 / (1.0 + (difference / OUTLIER).powi(2)) as f64;
            let row = [-gx, -gx * u, -gy, -gy * v];
            for i in 0..4 {
                b[i] += weight * row[i] * difference as f64;
                for j in 0..4 {
                    a[i][j] += weight * row[i] * row[j];
                }
            }
        }
        let before = *first_error.get_or_insert(error);
        let step = solve(a, b);
        if step.iter().all(|s| s.abs() < 0.005) {
            let found = p.map(|v| 2.0 * v);
            let recognised = error <= before / 2.0 || before < edges.len() as f64 * 2.0;
            let near = found[0].abs() + found[1].abs() < LIMIT && found[2].abs() + found[3].abs() < LIMIT;
            let [x, y, w, h] = rect;
            return (recognised && near)
                .then(|| [x + found[0] - found[1], y + found[2] - found[3], w + 2.0 * found[1], h + 2.0 * found[3]]);
        }
        (0..4).for_each(|i| p[i] += step[i]);
    }
    None
}

/// Gaussian elimination. The addition to the diagonal keeps zeros where the picture gives no answer.
fn solve(mut a: [[f64; 4]; 4], mut b: [f64; 4]) -> [f64; 4] {
    (0..4).for_each(|i| a[i][i] += 1.0);
    for i in 0..4 {
        for j in i + 1..4 {
            let k = a[j][i] / a[i][i];
            (i..4).for_each(|c| a[j][c] -= k * a[i][c]);
            b[j] -= k * b[i];
        }
    }
    for i in (0..4).rev() {
        b[i] = (b[i] - (i + 1..4).map(|c| a[i][c] * b[c]).sum::<f64>()) / a[i][i];
    }
    b
}
