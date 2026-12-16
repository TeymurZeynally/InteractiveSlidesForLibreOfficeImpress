#!/bin/bash
# Builds dist/interactive-slides-for-libreoffice-impress.oxt and the file that tells LibreOffice about this version.
# The programs for both systems are built in a container, so only Docker and Python are needed
set -euo pipefail
cd "$(dirname "$0")"
image=interactive-slides-for-libreoffice-impress-build
cache=$PWD/src/viewer/target/container
mkdir -p "$cache" dist

docker build --quiet --tag $image - < src/viewer/build.Dockerfile
docker run --rm --user "$(id -u):$(id -g)" --volume "$PWD/src/viewer:/src:ro" --volume "$cache:/cache" $image sh -euc '
    cargo build --release --locked
    cargo build --release --locked --target x86_64-pc-windows-gnu
    # What is inside the programs besides our code: libraries, the standard library of Rust, MinGW, the WebView2 loader
    rm -rf /cache/licenses && mkdir /cache/licenses
    cargo about generate --locked --fail --config licenses/about.toml --output-file /cache/licenses/libraries.txt licenses/about.hbs
    cp "$(rustc --print sysroot)/share/doc/rust/COPYRIGHT-library.html" /cache/licenses/rust-standard-library.html
    cp /usr/share/doc/mingw-w64-x86-64-dev/copyright /cache/licenses/mingw-w64.txt
    cp licenses/WebView2Loader.txt /cache/licenses/'

python3 - "$cache" <<'PYTHON'
import pathlib, shutil, sys, xml.etree.ElementTree as xml, zipfile
name, repository = 'interactive-slides-for-libreoffice-impress', 'https://github.com/TeymurZeynally/InteractiveSlidesForLibreOfficeImpress'
cache, extension, dist = pathlib.Path(sys.argv[1]), pathlib.Path('src/extension'), pathlib.Path('dist')
target = cache / 'target'

windows = target / 'x86_64-pc-windows-gnu/release'
loader = max(windows.glob('build/**/x64/WebView2Loader.dll'), key=lambda file: file.stat().st_mtime)
programs = dist / 'programs'
shutil.rmtree(programs, ignore_errors=True)
for system, files in {'linux-x86_64': [target / 'release/slide-viewer'],
                      'win32-x86_64': [windows / 'slide-viewer.exe', loader]}.items():
    (programs / system).mkdir(parents=True)
    for file in files:
        shutil.copy(file, programs / system)

with zipfile.ZipFile(dist / f'{name}.oxt', 'w', zipfile.ZIP_DEFLATED) as package:
    for path in sorted(extension.rglob('*')):
        if path.is_file() and '__pycache__' not in path.parts:
            package.write(path, path.relative_to(extension))
    package.write('LICENSE')
    for path in sorted((cache / 'licenses').iterdir()):
        package.write(path, 'licenses/' + path.name)
    for path in sorted(programs.glob('*/*')):
        package.write(path, 'bin' / path.relative_to(programs))

# LibreOffice reads this file at the address from description.xml and offers the new version
ids = {'d': 'http://openoffice.org/extensions/description/2006'}
about = xml.parse(extension / 'description.xml')
identifier, version = (about.find(f'd:{tag}', ids).get('value') for tag in ('identifier', 'version'))
(dist / f'{name}.update.xml').write_text(f'''<?xml version="1.0" encoding="UTF-8"?>
<description xmlns="http://openoffice.org/extensions/update/2006" xmlns:xlink="http://www.w3.org/1999/xlink">
  <identifier value="{identifier}"/>
  <version value="{version}"/>
  <update-download>
    <src xlink:href="{repository}/releases/download/v{version}/{name}.oxt"/>
  </update-download>
</description>
''')
print(dist / f'{name}.oxt', version)
PYTHON
