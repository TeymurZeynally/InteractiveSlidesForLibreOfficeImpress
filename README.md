<p align="right"><b>English</b> · <a href="README.ru.md">Русский</a></p>

<div align="center">

# Interactive Slides for LibreOffice Impress

**An extension that lets you show HTML animations right on your slides and step through them with an ordinary clicker.**

![LibreOffice](https://img.shields.io/badge/LibreOffice-7.4%2B-18A303?logo=libreoffice&logoColor=white)
![Linux](https://img.shields.io/badge/Linux-x86--64-FCC624?logo=linux&logoColor=black)
![Windows](https://img.shields.io/badge/Windows-x86--64-0078D4)
![Python](https://img.shields.io/badge/Python-extension-3776AB?logo=python&logoColor=white)
![Rust](https://img.shields.io/badge/Rust-viewer-000000?logo=rust&logoColor=white)
![MIT](https://img.shields.io/badge/license-MIT-blue)

![An animation about the OSI model during a slide show](assets/show.gif)

<sub>This is how it looks at a lecture: you press a button on the clicker, and the animation shows the next step.</sub>

</div>

## Why

When you explain how a packet travels through a network or how sine waves add up to a square wave, one picture is not enough: you want to show it happening. Making such an animation used to take a long time, but now you can describe it in plain words to an AI assistant such as ChatGPT or Claude and get a finished HTML page with buttons and a slider in a few minutes.

Showing it at a lecture is another matter, because Impress cannot open HTML. You have to minimize the presentation, look for the right browser tab, then go back to the slides, and do it again for every animation.

With this extension the animation is right on the slide, under the title, like any other picture. You press "next" on the clicker, and it shows the next step. When the steps run out, the next press opens a new slide, so there is no need to switch to a browser any more.

## What the extension can do

- The animation looks like part of the slide. There is no browser window or frame around it, and if the page has no background of its own, you see the background of the slide under it.
- You can go through the steps with a clicker or the keyboard, and use the mouse for the buttons and sliders inside the animation. If a student asks you to go back, the "back" button shows the previous step.
- All the HTML is kept inside the presentation, so a single `.odp` file is enough for the lecture.
- The same animation can be shown in different languages: the extension tells the page which language the presentation is in.
- The page has no access to the internet or to the files on your computer, even if somebody else sent you the presentation.
- If you need to give the presentation to someone with PowerPoint, the extension saves a copy for them with pictures instead of the animations.

## Quick start

1. Download the extension from the [LibreOffice Extensions](https://extensions.libreoffice.org/en/extensions/show/99885) catalogue or from the [Releases](../../releases) page: both have the same file, `interactive-slides-for-libreoffice-impress.oxt`. Double-click it, and LibreOffice itself will offer to install the extension. After that LibreOffice has to be restarted. New versions come out on GitHub first and are uploaded to the catalogue by hand, so they may appear there later.
2. Open Impress and choose **Tools → Check Interactive Slides**. The extension checks whether it can show animations on your computer, and if something is missing, it tells you what to install.
3. Now choose **Insert → Interactive Slide...** and pick an HTML file. For the first time take [osi-tcp-ip.html](examples/osi-tcp-ip.html) from the examples. The animation appears on the slide, and you can move and resize it like an ordinary picture.
4. Press `F5` and go through the slides.

<img src="assets/editor.png" alt="An animation on a slide in the Impress editor" width="820">

If you would rather have a look first, open [demo.odp](examples/demo.odp): it is a ready presentation with three animations already in it.

The animation does not move in the editor. To watch it without starting the slide show, double-click it, and it opens in a separate window. If you change the HTML later, there is no need to insert it again: right-click the animation and choose **Replace HTML...**, then its size and place on the slide stay the same. Just keep in mind that `Ctrl+Z` does not undo a replacement. The same menu has the command **Export HTML...**, which helps when the original file is lost but the presentation still has it.

## Examples

The [examples](examples) folder has three finished animations, all in English and Russian. You can insert them into your own presentation or simply open them in a browser.

### [The OSI model and TCP/IP](examples/osi-tcp-ip.html)

It all starts with a browser that needs a picture from a server. Then questions come up along the way: which program on the server should get the request, how to find the server itself, who should get the data on the nearest part of the path. The answer is the same every time - add one more header to the request. By the end it is clear why the model has so many layers and what each of them does. This animation was made for a lecture on backend development.

<img src="assets/osi.gif" alt="The OSI model and TCP/IP">

### [The Fourier series](examples/fourier-series.html)

Can a square wave be built from nothing but sine waves? The animation adds them one after another, and you see the sum gradually become like a square wave.

<img src="assets/fourier.gif" alt="The Fourier series">

### [Methane combustion](examples/methane-combustion.html)

Here you see how the bonds in methane and oxygen molecules break and how the very same atoms become carbon dioxide and water. An energy graph is drawn next to them, and it makes clear where the heat of burning comes from.

<img src="assets/methane.gif" alt="Methane combustion">

## During the slide show

While the animation still has steps, the "next" and "back" buttons go through them, and when the steps run out, the buttons go through the slides again. The rest is in the table:

| What you do | What happens |
|---|---|
| "next" on the clicker, `→`, `↓`, `PageDown`, `Enter`, space or a click outside the animation | the next step plays, and after the last one the next slide opens |
| "back" on the clicker, `←`, `↑`, `PageUp`, `Backspace` | the animation goes one step back, and from the first step the previous slide opens |
| a click on the animation itself | whatever you clicked works: a button, a slider |
| a click in the presenter console | the next slide opens at once, even if there are steps left |
| `Esc` | the slide show ends |

Ordinary Impress effects work on such a slide too: they play first, and then come the steps of the animation. If there are several animations on a slide, they go one after another.

You can show the slides on a projector and look at the presenter console yourself. The animation does not move in the console though, you only see its first frame there.

<img src="assets/presenter.png" alt="The presenter console on one screen, the slide show on the other" width="820">

## How to make your own animation

You do not have to write code for this. Describe to an AI assistant what you want to show, and add what the page should be like for the extension to be able to step through it. Here is a prompt to start from:

> Make an HTML page that explains how a hash table works in 8 steps. Each step is a short animation. When it is over, the page does nothing until I press a button. At the bottom there should be a slider and the buttons "back", "play" and "next".
>
> Examples of such pages are here: https://github.com/TeymurZeynally/InteractiveSlidesForLibreOfficeImpress/tree/main/examples. Look at how the steps, the slider and the buttons are made in them, and do the same.
>
> Define the object `window.viz = { steps, t, playing, next(), prev(), seek(t) }`. `steps` is the array of steps, `t` is the current position from 0 to `steps.length - 1`, `playing` tells whether the animation is running now. `next()` and `prev()` play the next and the previous step, `seek(t)` jumps straight to a position.
>
> Add `<meta name="slide-size" content="1600x740">` to `<head>`. Do not set a background for the page. Everything must be in one file, without external scripts, fonts and pictures.

If your assistant does not open links, attach any file from the [examples](examples) folder to the prompt.

The object `window.viz` lets the extension know how many steps the animation has and switch between them. You can put a page without it on a slide too, but there will be nothing to step through, and "next" will open the next slide at once.

The line `slide-size` tells the extension what shape the animation should have on the slide. Without it the animation gets the proportions 16:9. And it is better not to set a background, otherwise the animation ends up in a white rectangle on a coloured slide.

It has to be one file because the page has no internet on a slide, and a script or a font from another site simply will not load. Pictures and fonts can be built right into the HTML with `data:`, AI assistants know how to do that.

One more small thing. The extension opens the page with parameters in the address, for example `?embed&lang=en-US`. From `embed` the page can tell that it is shown on a slide and hide what is not needed there: the examples hide the choice of language this way. And `lang` holds the language of the presentation. If you do not need this, you can ignore the parameters.

## If you need PowerPoint

The animations will not work in PowerPoint. What is more, if you simply save the presentation as `.pptx`, LibreOffice drops them from the slides. So there is a separate command for this case, **Tools → Save a Copy for PowerPoint...**: the copy has pictures where the animations were, and your presentation stays as it was.

## What you need

- LibreOffice 7.4 or newer.
- Windows 11, or Windows 10 version 1809 or newer with Microsoft Edge WebView2 installed. An x86-64 processor.
- Or Linux, also on x86-64, with the WebKitGTK 4.1 library. The package is called `libwebkit2gtk-4.1-0` in Debian and Ubuntu, `webkit2gtk4.1` in Fedora, and `webkit2gtk-4.1` in Arch and Manjaro.

The extension has been tested with LibreOffice 26.2 on Windows 11 and on Linux with KDE Plasma. In the oldest version, 7.4, only inserting and saving have been tested. I have not got round to Windows 10 or to LibreOffice from Flatpak and Snap yet, so there may be surprises there. The extension does not work on macOS for now.

## What to know before the lecture

- Do not draw shapes and arrows over an animation: it will cover them during the slide show. Next to it you can draw anything.
- You cannot type into a field inside an animation, because Impress takes all the key presses during the slide show.
- Links to websites do not open during the slide show. On Linux nothing happens after a click, and on Windows an error page appears where the animation was. To get the animation back, go to another slide and return.
- If there are many slides, the slide show starts with a short pause. At a lecture of 51 slides it took a second and a half.
- On Windows the first insertion can take a few seconds: the antivirus checks an unfamiliar program.
- If a Linux laptop is in power saving mode, the animation is noticeably less smooth. It is better to turn this mode off before the lecture.
- If KDE uses a fractional screen scale, for example 150%, mouse clicks on the animation miss their target. This is a bug in LibreOffice itself, and it does not affect the clicker and the keyboard. A scale of 200% helps, or starting LibreOffice with the variable `SAL_USE_VCLPLUGIN=gtk3`.

## Architecture

LibreOffice has no browser in it, so it cannot show HTML by itself. But a slide can hold an embedded object: this is how presentations store charts and formulas. And during the slide show an extension can draw in the place of this object itself, right in the Impress window. Everything is built on these two features.

The extension itself is written in Python and works inside LibreOffice. It keeps the HTML in the presentation, follows the slide show and draws ready frames on the slide. The frames are made for it by a separate program, `slide-viewer`, written in Rust. It opens the page in the browser engine that the system already has and gives the extension what the page looks like.

<img src="assets/components.svg" alt="UML component diagram">

<sub>A UML component diagram. A circle on a stem is an interface that a component provides, and a dashed arrow shows who uses this interface.</sub>

There are two parts inside the extension. `document` is responsible for everything you do in the editor: the menu items, inserting and saving animations. `show` works during the slide show: it catches key presses and the mouse and puts frames on the screen.

### Where an animation is stored

An `.odp` file is an ordinary zip archive. Each animation gets its own folder in it, where the extension puts three files:

```
lecture.odp
└── Object 1/
    ├── index.html     the page itself
    ├── preview.png    a picture of the first frame
    └── about.json     the version of the format and the name of the original file
```

LibreOffice shows the picture `preview.png` by itself, without the extension. That is why you can see the animation in the editor, in a PDF and on somebody else's computer without the extension, only it does not move there.

### What happens during the slide show

As soon as you start the slide show, the extension starts `slide-viewer`. When it comes to a slide with an animation, the extension passes the HTML to the program. The page needs some time to load, so at first the audience sees a picture of the first frame, and then it smoothly turns into the live animation.

Now you press "next" on the clicker. The extension catches this key press so that Impress does not change the slide, and asks `slide-viewer` to show the next step. The program calls `viz.next()` on the page, and the animation starts. While it is running, `slide-viewer` puts frames into shared memory, and the extension brings them to the screen right away. At a resolution of 2560×1440 this gives about 48 frames per second.

When the steps run out, `slide-viewer` reports it, and the extension opens the next slide. And if the program suddenly crashes in the middle of a lecture, the slide show does not stop, there will just be pictures instead of the animations. The same happens if the page itself hangs: the extension waits five seconds for an answer and then gives the keys back to Impress.

### Why it is made this way

The extension could have had a browser of its own. But then it would be larger than 100 MB, and a new version would have to come out every time a vulnerability is found in the browser. The engine that the system already has is updated together with it, and the whole extension takes less than 2 MB.

`slide-viewer` is a separate program in case some page hangs or crashes the engine. Then only the program breaks, and LibreOffice with your presentation keeps working.

The first version opened a transparent window with a browser over the slide. That is simpler, but on Linux not every desktop environment supports such windows, so I had to switch to ready frames.

And finally, the extension uses only the documented LibreOffice API. Some things could be done faster with workarounds, but such solutions usually break when a new version comes out.

## Security

A page on a slide is a program, and if somebody sent you the presentation, you cannot know in advance what this program does. So `slide-viewer` only lets it draw and respond to clicks. It will not be able to get to the internet, read a file from the disk, save something to your downloads or open a new window. All it can see is its own slide: the picture of the slide and other animations on it, but it has nowhere to send them.

The protection has several layers, so that a mistake in one of them does not open anything. A CSP policy forbids the page to use the network, and a restricted `iframe` does not let it open windows and download files. If a page does get around these rules, its requests go to an address where nobody answers: that is how the engine itself is set up. WebRTC can get around even that, so it is turned off separately.

Besides, the engines themselves keep pages apart from the rest of the system. WebView2 on Windows always does it, and WebKitGTK on Linux does it with the programs `bwrap` and `xdg-dbus-proxy`. Some systems, for example Ubuntu 24.04, may not allow `bwrap` to work. Then this layer is missing, but the others stay.

To back this up, the tests have a page that tries to get out in different ways, and GitHub Actions runs it on every build. If you have found a way that is not there, please write about it in [Issues](../../issues).

The extension also needs temporary files during a slide show. It encrypts the copy of the presentation with a random password, so even if LibreOffice crashes, the disk will not have an open copy of a presentation that you have protected with a password. Pages and pictures of the slides are in a separate folder, and `slide-viewer` deletes it as soon as the slide show is over.

In the editor the page does not run at all, you only see a picture there. Its code runs when you insert the animation, open it with a double click or show the slides.

## Development

```
src/extension/    the extension in Python
src/viewer/       the program slide-viewer in Rust
examples/         example animations and a ready presentation
tests/            tests
assets/           pictures for the README
```

To build it you only need Docker and Python. The program `slide-viewer` is built in a container, for Linux and Windows at once.

```bash
./build.sh                # build dist/interactive-slides-for-libreoffice-impress.oxt
tests/document/test.py    # insertion, saving, the copy for PowerPoint
tests/viewer/test.py      # slide-viewer apart from LibreOffice
tests/viewer/isolation.py # a page tries to get to the network and the files
tests/show/linux.sh       # the slide show: keys, mouse, screenshots
```

The first three tests are quick, and GitHub Actions runs them after every build.

The last test does not run there, because it needs a real desktop and several minutes. You have to run it yourself before a new version comes out. It starts a real slide show, presses keys and compares screenshots. On Linux it all happens on a separate virtual screen, so you can keep working. On Windows the test takes over your screen:

```
"C:\Program Files\LibreOffice\program\python.exe" tests\show\run.py
```

If the extension behaves strangely, start LibreOffice with the variable `INTERACTIVE_SLIDES_LOG=/path/to/file`, and all the errors will be written to this file.

## License

The code is distributed under the [MIT](LICENSE) license. This is an independent project, not affiliated with The Document Foundation, which owns the LibreOffice trademark.

The program `slide-viewer` contains code by other people: Rust libraries and the WebView2 loader by Microsoft. The texts of their licenses are inside the `.oxt` file, in the `licenses` folder. It is an ordinary zip archive that any archiver can open.

The animation about the OSI model uses router images from [draw.io](https://github.com/jgraph/drawio), which come with [their own terms](https://github.com/jgraph/drawio#license), and logos from [Simple Icons](https://simpleicons.org) (CC0). The fonts in all the examples are Noto Sans and Liberation Mono, the text of their license is in [OFL.txt](licenses/OFL.txt).
