# dotfiles

This is the ragtag collection of my various dotfiles. Use at your peril!

**Dotfiles included:**

  - [X] ~/.tmux_conf
  - [X] ~/.bashrc
  - [X] ~/.bash_aliases
  - [ ] ~/.zshrc
  - [X] ~/.vimrc
  - [X] ~/.gitconfig

## Extras

### Fstab

These are some good options when using a shared partition between Windows &
Linux for a Steam installation

- The uid/gid need to be set to avoid everything being root-owned

```
UUID=XXXXXX /mnt/X/ ntfs defaults,uid=1000,gid=1000,errors=remount-ro 0 0 
```

## Aesthetic CLI tools

### Streaming tools

These are made to be used in a massive font size/zoom level, I use them when streaming to try and give some info about me and the stream that's pretty/eye-catching and easy to read

**countdown**

![Peek 2022-04-14 20-51](https://user-images.githubusercontent.com/9894426/163377127-1c0a8229-2056-4db6-a2eb-754cf194171d.gif)

**bigfetch**

![image](https://user-images.githubusercontent.com/9894426/163378010-4d697167-40f7-4653-9fa9-f6d441518a2b.png)

### Webcam stream

`webcam-stream` publishes the webcam + mic through a MediaMTX container and records
10-minute fragmented-MP4 segments to `~/Videos/webcam`. It also starts
`webcam-stream-ui`, a small local player at `http://<lan-ip>:8890/` with:

- a fullscreen-first live WebRTC player with auto-hiding controls
- a recordings drawer (thumbnails, durations, seeking)
- motion analysis: each recording shows a movement count and mini timeline, with matching points of interest on the player timeline
- HEVC recordings are converted once to a browser-playable H.264 proxy in `~/.cache/webcam-ui/proxies` on first play
- keyboard shortcuts: `space`/`k` play, `f` fullscreen, `m` mute, `r` recordings, `left`/`right` seek, `n`/`p` next/previous moment, `i` picture-in-picture (live), `l` back to live

Useful environment overrides: `UI_PORT=8890`, `RECORD_DIR=~/Videos/webcam`,
`PATH_NAME=cam`, `RECORD=1|0`, `SIZE=1280x720`, `FPS=30`, `ENC=nvenc|x264`.
Set `TRANSCODE_ENCODER=libx264` if you want to force CPU transcoding instead of NVENC.
Motion analysis is cached under `~/.cache/webcam-ui/motion`; set `MOTION_HWACCEL=none` to
force CPU decoding.
