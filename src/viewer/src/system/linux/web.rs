//! The web view of WebKitGTK. Every page is opened through `web_view`, so the limits are the same everywhere.

use super::ADDRESS;
use crate::page::{self, Page};
use gtk::{gio, glib, prelude::*};
use std::process::{Command, Stdio};
use webkit2gtk::{
    AutoplayPolicy, DownloadExt, FileChooserRequestExt, NavigationPolicyDecision, NavigationPolicyDecisionExt, NetworkProxyMode,
    NetworkProxySettings, PermissionRequestExt, PolicyDecisionExt, PolicyDecisionType, SecurityManagerExt, Settings, SettingsExt,
    URIRequestExt, URISchemeRequest, URISchemeRequestExt, URISchemeResponse, URISchemeResponseExt, UserContentInjectedFrames,
    UserContentManager, UserContentManagerExt, UserScript, UserScriptInjectionTime, WebContext, WebContextExt, WebView, WebViewExt,
    WebsiteDataManagerExt, WebsitePolicies,
};

/// `on_message` gets the messages of the page. A transparent page is only for pictures that are made once:
/// in WebKit 2.54 everything that does not move disappears from it
pub fn web_view(page: &Page, transparent: bool, on_message: impl Fn(String) + 'static) -> WebView {
    let context = WebContext::new_ephemeral();
    context.set_sandbox_enabled(sandbox_works());
    if let Some(data) = context.website_data_manager() {
        let nowhere = &mut NetworkProxySettings::new(Some(page::NO_PROXY), &[]);
        data.set_network_proxy_settings(NetworkProxyMode::Custom, Some(nowhere));
    }
    context.connect_download_started(|_, download| download.cancel());
    context.set_use_system_appearance_for_scrollbars(false);
    if let Some(security) = context.security_manager() {
        security.register_uri_scheme_as_secure("slide");
    }
    let page = page.clone();
    context.register_uri_scheme("slide", move |request| respond(&page, request));

    let content = UserContentManager::new();
    content.connect_script_message_received(Some("ipc"), move |_, message| {
        if let Some(text) = message.js_value() {
            on_message(text.to_string())
        }
    });
    content.register_script_message_handler("ipc");
    let script = page::script("webkit.messageHandlers.ipc.postMessage");
    content.add_script(&UserScript::new(&script, UserContentInjectedFrames::AllFrames, UserScriptInjectionTime::Start, &[], &[]));

    let settings = Settings::new();
    settings.set_enable_webrtc(false);
    settings.set_enable_media_stream(false);
    settings.set_enable_dns_prefetching(false);

    let web = WebView::builder()
        .web_context(&context)
        .user_content_manager(&content)
        .settings(&settings)
        .website_policies(&WebsitePolicies::builder().autoplay(AutoplayPolicy::Allow).build())
        .build();
    if transparent {
        web.set_background_color(&gtk::gdk::RGBA::new(0., 0., 0., 0.));
    }
    refuse(&web);
    web.load_uri(ADDRESS);
    web
}

/// Everything that a page may ask the program for
fn refuse(web: &WebView) {
    web.connect_create(|_, _| None);
    web.connect_permission_request(|_, request| {
        request.deny();
        true
    });
    web.connect_run_file_chooser(|_, request| {
        request.cancel();
        true
    });
    web.connect_script_dialog(|_, _| true);
    web.connect_print(|_, _| true);
    web.connect_context_menu(|_, _, _, _| true);
    web.connect_decide_policy(|_, decision, kind| {
        let url = decision
            .downcast_ref::<NavigationPolicyDecision>()
            .and_then(|d| d.navigation_action())
            .and_then(|action| action.request())
            .and_then(|request| request.uri());
        match kind {
            PolicyDecisionType::NavigationAction if url.is_some_and(|url| page::allowed(&url)) => decision.use_(),
            PolicyDecisionType::NavigationAction | PolicyDecisionType::NewWindowAction => decision.ignore(),
            _ => return false,
        }
        true
    });
}

fn respond(page: &Page, request: &URISchemeRequest) {
    let answer = page.respond(&request.path().unwrap_or_default());
    let headers = soup::MessageHeaders::new(soup::MessageHeadersType::Response);
    answer.headers().iter().for_each(|(name, value)| headers.append(name, value));
    let body = glib::Bytes::from(&answer.body);
    let response = URISchemeResponse::new(&gio::MemoryInputStream::from_bytes(&body), body.len() as i64);
    response.set_status(answer.status as u32, None);
    response.set_content_type(answer.mime);
    response.set_http_headers(headers);
    request.finish_with_response(&response);
}

/// WebKit runs its processes in bubblewrap. Some systems forbid it to ordinary programs, for example Ubuntu 24.04 and
/// containers, and then WebKit with the sandbox does not start at all
fn sandbox_works() -> bool {
    let runs = |program: &str, arguments: &[&str]| {
        let command = Command::new(program).args(arguments).stdin(Stdio::null()).stdout(Stdio::null()).stderr(Stdio::null()).status();
        command.is_ok_and(|status| status.success())
    };
    runs("bwrap", &["--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "--unshare-all", "true"])
        && runs("xdg-dbus-proxy", &["--version"])
}
