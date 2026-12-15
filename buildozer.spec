[app]
title = Chess Master
package.name = chessmaster
package.domain = org.negugldisk
source.dir = .
source.include_exts = py,png,jpg,ttf
version = 8.1
requirements = python3,pygame
orientation = portrait
fullscreen = 1
icon.filename = %(source.dir)s/icon.png
presplash.filename = %(source.dir)s/presplash.png
android.archs = arm64-v8a, armeabi-v7a
android.api = 33
android.minapi = 21
android.accept_sdk_license = True
p4a.bootstrap = sdl2
android.permissions =

[buildozer]
log_level = 2
warn_on_root = 1
