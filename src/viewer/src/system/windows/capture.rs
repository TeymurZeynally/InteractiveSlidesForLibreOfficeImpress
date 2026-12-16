//! Pictures of a visual: Windows.Graphics.Capture makes them in the memory of the video card, here they are copied out.

use crate::Failure;
use std::{
    cell::{Cell, RefCell},
    rc::Rc,
};
use windows::{
    core::{Error, IInspectable, Interface},
    Foundation::{TimeSpan, TypedEventHandler},
    Graphics::{Capture::*, DirectX::Direct3D11::IDirect3DDevice, DirectX::DirectXPixelFormat, SizeInt32},
    Win32::{
        Foundation::HMODULE,
        Graphics::{Direct3D::*, Direct3D11::*, Dxgi::Common::*, Dxgi::IDXGIDevice},
        System::WinRT::Direct3D11::*,
    },
    UI::Composition::Visual,
};

pub struct Capture {
    context: ID3D11DeviceContext,
    /// The picture is copied here from the memory of the video card
    copy: ID3D11Texture2D,
    frame: Rc<RefCell<Option<Direct3D11CaptureFrame>>>,
    changed: Rc<Cell<bool>>,
    _session: GraphicsCaptureSession,
}

impl Capture {
    pub unsafe fn new(visual: &Visual, width: i32, height: i32) -> Result<Self, Failure> {
        let (device, context) = video_card()?;
        let for_capture: IDirect3DDevice = CreateDirect3D11DeviceFromDXGIDevice(&device.cast::<IDXGIDevice>()?)?.cast()?;
        let size = SizeInt32 { Width: width, Height: height };
        // One picture is kept for `pixels`, the next ones go to the other places
        let pool = Direct3D11CaptureFramePool::Create(&for_capture, DirectXPixelFormat::B8G8R8A8UIntNormalized, 3, size)?;
        let (frame, changed) = (Rc::new(RefCell::new(None::<Direct3D11CaptureFrame>)), Rc::new(Cell::new(false)));
        let (last, new) = (OneThread(frame.clone()), OneThread(changed.clone()));
        pool.FrameArrived(&TypedEventHandler::<Direct3D11CaptureFramePool, IInspectable>::new(move |pool, _| {
            let (last, new) = (&last, &new);
            while let Ok(next) = pool.ok()?.TryGetNextFrame() {
                if let Some(old) = last.0.replace(Some(next)) {
                    old.Close()?;
                }
                new.0.set(true);
            }
            Ok(())
        }))?;
        let session = pool.CreateCaptureSession(&GraphicsCaptureItem::CreateFromVisual(visual)?)?;
        // Old versions of Windows do not have these settings
        let _ = session.SetIsCursorCaptureEnabled(false);
        let _ = session.SetIsBorderRequired(false);
        // The default interval is a little longer than a frame of the screen, so every second one is lost
        let _ = session.SetMinUpdateInterval(TimeSpan { Duration: 10_000 });
        session.StartCapture()?;
        let copy = texture(&device, width as u32, height as u32)?;
        Ok(Self { context, copy, frame, changed, _session: session })
    }

    /// There is a new picture since the last call
    pub fn changed(&self) -> bool {
        self.changed.take()
    }

    /// Gives the upper left part of the picture: four bytes per pixel, blue is the first. The second number is the length of a row
    pub fn pixels(&self, [width, height]: [usize; 2], read: impl FnOnce(&[u8], usize)) -> Result<(), Failure> {
        let frame = self.frame.borrow();
        let surface = frame.as_ref().ok_or("the page has no picture")?.Surface()?;
        let part = D3D11_BOX { left: 0, top: 0, front: 0, right: width as u32, bottom: height as u32, back: 1 };
        // SAFETY: the texture is as large as the page, its memory is read only until Unmap
        unsafe {
            let texture: ID3D11Texture2D = surface.cast::<IDirect3DDxgiInterfaceAccess>()?.GetInterface()?;
            self.context.CopySubresourceRegion(&self.copy, 0, 0, 0, 0, &texture, 0, Some(&part));
            let mut map = D3D11_MAPPED_SUBRESOURCE::default();
            self.context.Map(&self.copy, 0, D3D11_MAP_READ, 0, Some(&mut map))?;
            let row = map.RowPitch as usize;
            read(std::slice::from_raw_parts(map.pData as *const u8, row * (height - 1) + width * 4), row);
            self.context.Unmap(&self.copy, 0);
        }
        Ok(())
    }
}

/// The handler must be movable between threads, but the pool without `CreateFreeThreaded` calls it in the thread that made it
struct OneThread<T>(T);
unsafe impl<T> Send for OneThread<T> {}

/// The processor does the work if there is no video card
unsafe fn video_card() -> Result<(ID3D11Device, ID3D11DeviceContext), Failure> {
    let create = |kind| {
        let (mut device, mut context) = (None, None);
        let flags = D3D11_CREATE_DEVICE_BGRA_SUPPORT;
        D3D11CreateDevice(None, kind, HMODULE::default(), flags, None, D3D11_SDK_VERSION, Some(&mut device), None, Some(&mut context))?;
        Ok::<_, Error>(device.zip(context))
    };
    Ok(create(D3D_DRIVER_TYPE_HARDWARE).or_else(|_| create(D3D_DRIVER_TYPE_WARP))?.ok_or("no Direct3D")?)
}

/// Memory that the program can read
unsafe fn texture(device: &ID3D11Device, width: u32, height: u32) -> Result<ID3D11Texture2D, Failure> {
    let description = D3D11_TEXTURE2D_DESC {
        Width: width,
        Height: height,
        MipLevels: 1,
        ArraySize: 1,
        Format: DXGI_FORMAT_B8G8R8A8_UNORM,
        SampleDesc: DXGI_SAMPLE_DESC { Count: 1, Quality: 0 },
        Usage: D3D11_USAGE_STAGING,
        CPUAccessFlags: D3D11_CPU_ACCESS_READ.0 as u32,
        ..Default::default()
    };
    let mut texture = None;
    device.CreateTexture2D(&description, None, Some(&mut texture))?;
    Ok(texture.ok_or("no texture")?)
}
