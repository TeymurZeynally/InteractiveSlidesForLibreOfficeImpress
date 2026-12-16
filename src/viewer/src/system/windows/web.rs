//! WebView2. Every page is opened through `environment` and `limit`, so the limits are the same everywhere.

use super::ADDRESS;
use crate::{
    page::{self, Page},
    Failure,
};
use std::sync::mpsc;
use webview2_com::{
    take_pwstr, wait_with_pump, AddScriptToExecuteOnDocumentCreatedCompletedHandler, CoreWebView2EnvironmentOptions,
    CreateCoreWebView2CompositionControllerCompletedHandler, CreateCoreWebView2ControllerCompletedHandler,
    CreateCoreWebView2EnvironmentCompletedHandler, DownloadStartingEventHandler, LaunchingExternalUriSchemeEventHandler,
    Microsoft::Web::WebView2::Win32::*, NavigationStartingEventHandler, NewWindowRequestedEventHandler,
    PermissionRequestedEventHandler, WebMessageReceivedEventHandler, WebResourceRequestedEventHandler,
};
use windows::{
    core::{Error, Interface, HSTRING, PCWSTR, PWSTR},
    Win32::{Foundation::HWND, UI::Shell::SHCreateMemStream},
};

/// The engine has no way to the network. A proxy does not concern names, this computer itself and WebRTC, so they have
/// settings of their own
fn arguments() -> String {
    format!(
        "--proxy-server={} --proxy-bypass-list=<-loopback> --host-resolver-rules=\"MAP * ~NOTFOUND\" \
         --force-webrtc-ip-handling-policy --webrtc-ip-handling-policy=disable_non_proxied_udp \
         --autoplay-policy=no-user-gesture-required",
        page::NO_PROXY
    )
}

/// The processes of the web view, the same for all its windows
pub unsafe fn environment() -> Result<ICoreWebView2Environment10, Failure> {
    let options = CoreWebView2EnvironmentOptions::default();
    options.set_additional_browser_arguments(arguments());
    // By default the files of WebView2 appear beside the program
    let folder = std::env::temp_dir().join("interactive-slides-for-libreoffice-impress").join("web");
    let (done, result) = mpsc::channel();
    let handler = CreateCoreWebView2EnvironmentCompletedHandler::create(Box::new(move |code, environment| {
        let _ = done.send(code.map(|_| environment));
        Ok(())
    }));
    let options: ICoreWebView2EnvironmentOptions = options.into();
    CreateCoreWebView2EnvironmentWithOptions(PCWSTR::null(), &HSTRING::from(folder.as_path()), &options, &handler)?;
    Ok(wait_with_pump(result)??.ok_or("no WebView2")?.cast()?)
}

unsafe fn private(environment: &ICoreWebView2Environment10) -> windows::core::Result<ICoreWebView2ControllerOptions> {
    let options = environment.CreateCoreWebView2ControllerOptions()?;
    options.SetIsInPrivateModeEnabled(true)?;
    Ok(options)
}

/// Draws into a visual
pub unsafe fn composition(environment: &ICoreWebView2Environment10, window: HWND) -> Result<ICoreWebView2CompositionController, Failure> {
    let (done, result) = mpsc::channel();
    let handler = CreateCoreWebView2CompositionControllerCompletedHandler::create(Box::new(move |code, controller| {
        let _ = done.send(code.map(|_| controller));
        Ok(())
    }));
    environment.CreateCoreWebView2CompositionControllerWithOptions(window, &private(environment)?, &handler)?;
    Ok(wait_with_pump(result)??.ok_or("no WebView2 controller")?)
}

/// Draws into a window
pub unsafe fn controller(environment: &ICoreWebView2Environment10, window: HWND) -> Result<ICoreWebView2Controller, Failure> {
    let (done, result) = mpsc::channel();
    let handler = CreateCoreWebView2ControllerCompletedHandler::create(Box::new(move |code, controller| {
        let _ = done.send(code.map(|_| controller));
        Ok(())
    }));
    environment.CreateCoreWebView2ControllerWithOptions(window, &private(environment)?, &handler)?;
    Ok(wait_with_pump(result)??.ok_or("no WebView2 controller")?)
}

/// Gives the web view our page and refuses everything else. `on_message` gets the messages of the page
pub unsafe fn limit(
    environment: &ICoreWebView2Environment10, web: &ICoreWebView2, page: &Page, on_message: impl Fn(String) + 'static,
) -> Result<(), Failure> {
    let settings: ICoreWebView2Settings8 = web.Settings()?.cast()?;
    settings.SetAreDevToolsEnabled(false)?;
    settings.SetAreDefaultContextMenusEnabled(false)?;
    settings.SetAreDefaultScriptDialogsEnabled(false)?;
    settings.SetAreHostObjectsAllowed(false)?;
    settings.SetAreBrowserAcceleratorKeysEnabled(false)?;
    settings.SetIsStatusBarEnabled(false)?;
    settings.SetIsZoomControlEnabled(false)?;
    settings.SetIsPasswordAutosaveEnabled(false)?;
    settings.SetIsGeneralAutofillEnabled(false)?;
    settings.SetIsReputationCheckingRequired(false)?;

    refuse(web)?;
    let mut token = 0;
    web.add_WebMessageReceived(
        &WebMessageReceivedEventHandler::create(Box::new(move |_, message| {
            let mut text = PWSTR::null();
            message.ok_or_else(Error::empty)?.TryGetWebMessageAsString(&mut text)?;
            on_message(take_pwstr(text));
            Ok(())
        })),
        &mut token,
    )?;
    let (pages, environment) = (page.clone(), environment.clone());
    web.AddWebResourceRequestedFilter(&HSTRING::from(format!("{ADDRESS}*")), COREWEBVIEW2_WEB_RESOURCE_CONTEXT_ALL)?;
    web.add_WebResourceRequested(
        &WebResourceRequestedEventHandler::create(Box::new(move |_, request| {
            let request = request.ok_or_else(Error::empty)?;
            let mut url = PWSTR::null();
            request.Request()?.Uri(&mut url)?;
            let answer = pages.respond(take_pwstr(url).strip_prefix(ADDRESS).unwrap_or("-"));
            let headers: String = answer.headers().iter().map(|(name, value)| format!("{name}: {value}\r\n")).collect();
            let body = SHCreateMemStream(Some(&answer.body));
            let reason = HSTRING::from(if answer.status == 200 { "OK" } else { "Not Found" });
            let response = environment.CreateWebResourceResponse(body.as_ref(), answer.status.into(), &reason, &HSTRING::from(headers))?;
            request.SetResponse(&response)
        })),
        &mut token,
    )?;

    let script = HSTRING::from(page::script("chrome.webview.postMessage"));
    let target = web.clone();
    AddScriptToExecuteOnDocumentCreatedCompletedHandler::wait_for_async_operation(
        Box::new(move |handler| target.AddScriptToExecuteOnDocumentCreated(&script, &handler).map_err(Into::into)),
        Box::new(|code, _| code),
    )?;
    Ok(())
}

/// Everything that a page may ask the program for
unsafe fn refuse(web: &ICoreWebView2) -> Result<(), Failure> {
    let mut token = 0;
    let navigation = NavigationStartingEventHandler::create(Box::new(|_, navigation| {
        let navigation = navigation.ok_or_else(Error::empty)?;
        let mut url = PWSTR::null();
        navigation.Uri(&mut url)?;
        navigation.SetCancel(!page::allowed(&take_pwstr(url)))
    }));
    web.add_NavigationStarting(&navigation, &mut token)?;
    web.add_FrameNavigationStarting(&navigation, &mut token)?;
    // A request that is handled without a window is refused
    web.add_NewWindowRequested(
        &NewWindowRequestedEventHandler::create(Box::new(|_, request| request.ok_or_else(Error::empty)?.SetHandled(true))),
        &mut token,
    )?;
    web.add_PermissionRequested(
        &PermissionRequestedEventHandler::create(Box::new(|_, request| {
            request.ok_or_else(Error::empty)?.SetState(COREWEBVIEW2_PERMISSION_STATE_DENY)
        })),
        &mut token,
    )?;
    web.cast::<ICoreWebView2_4>()?.add_DownloadStarting(
        &DownloadStartingEventHandler::create(Box::new(|_, download| {
            let download = download.ok_or_else(Error::empty)?;
            download.SetCancel(true)?;
            download.SetHandled(true)
        })),
        &mut token,
    )?;
    web.cast::<ICoreWebView2_18>()?.add_LaunchingExternalUriScheme(
        &LaunchingExternalUriSchemeEventHandler::create(Box::new(|_, launch| launch.ok_or_else(Error::empty)?.SetCancel(true))),
        &mut token,
    )?;
    Ok(())
}

pub fn run_script(web: &ICoreWebView2, script: &str) {
    let _ = unsafe { web.ExecuteScript(&HSTRING::from(script), None) };
}
