![NVDA Logo](https://www.nvaccess.org/files/nvda/documentation/userGuide/images/nvda.ico)

# xTrack

Your audio, video and image workshop, one hotkey away. xTrack adds a menu to File Explorer to convert, trim, merge, split, enhance and resize media, and records your system sound and microphone.

**author:** chai chaimee

**url:** https://github.com/chaichaimee/xTrack

## Introduction

xTrack is an NVDA add-on for working with audio, video and image files without opening a separate editing program. Select files in File Explorer, press Alt+Windows+X, and choose what you want to do.

It also includes a sound recorder that captures what your computer is playing, your microphone, or both, and can be started and stopped from any program.

Every dialog is built for keyboard use, and xTrack speaks progress and results as it works.

## Hot Keys

**Alt+Windows+X**

- Single Tap : Open the xTrack menu

**Ctrl+Shift+Space**

- Single Tap : Start recording; press again to pause; press again to continue

**Ctrl+Windows+Space**

- Single Tap : Stop recording (when nothing is being recorded, the key goes to the current program)

You can change these keys in NVDA's Input Gestures dialog, under the xTrack category.

## Features

### Before You Start

xTrack uses two tools, ffmpeg.exe and ffprobe.exe. They are kept in the shared folder ChaiChaimee\\bin inside your NVDA configuration folder. If they are missing, NVDA says "ffmpeg.exe or ffprobe.exe not found". xTrack does not download these two tools.

Supported file types:

- Audio: mp3, wav, ogg, flac, m4a, aac, amr, caf, opus, 3ga, wma, m4r, alac, aiff, aif, pcm
- Video: mp4, avi, mkv, mov, wmv, flv, webm, m4v, 3gp, 3g2, ts, mts, m2ts, m3u8, ogv, h264, hevc, 264, 265, vob
- Image: jpg, jpeg, png, bmp, tiff, tif, webp, avif, gif, ico, svg, heic, heif, jxl, dng, raw, apng

### The xTrack Menu

The menu shows only the commands that fit your current selection. If you select a single folder, the supported files directly inside it are used.

1. In File Explorer, select one or more files, or a folder.
2. Press Alt+Windows+X.
3. Move with Up and Down Arrow. The list wraps around at both ends.
4. Press Enter to run a command, or Escape to close the menu.

- Convert Audio: audio or video files selected
- Convert Video, Extract Audio, Video Info: video files selected
- Convert MP3 to MP4: an MP3 file selected (the first one is used)
- Merge MP3: two or more MP3 files selected
- Trim Audio/Video File: audio or video files selected
- Split Audio, Split Album By Tracks: exactly one audio file selected
- Split Track by Silent: one or more audio files selected
- Resize Image, Image Info: image files selected
- MP3 Gain, MP3 Quality Modifier, Mixdown, Record Settings: always available

### Recording

Record the computer's sound, your microphone, or both, while you work in any program.

1. Open the xTrack menu, choose Record Settings, set your options and press OK.
2. Press Ctrl+Shift+Space. NVDA says "start". With Count-in turned on, you hear three low beeps and one high beep first.
3. Press Ctrl+Shift+Space to pause, and press it again to continue. The system sound is muted in the recording for a moment around these announcements.
4. Press Ctrl+Windows+Space to stop. NVDA tells you the folder where the recording was saved. For a long save it says "stopped, saving the file" and announces the folder when saving is done.

Example: to record an online lesson together with your own comments, choose System and Microphone (Merged), start recording, then play the lesson.

### Record Settings

- Recording Mode: System and Microphone (Merged), which is the default; System and Microphone (Separate Files); System Only; or Microphone Only
- Microphone Device(s): check one or more microphones to mix them together; leave all unchecked for automatic
- System Audio Device: Automatic or a chosen output device
- Format: mp3 (default), wav or m4a
- MP3 Quality or AAC Bitrate: 64 to 320 kbps, default 192
- Microphone Volume and System Volume: 0 to 300 percent, default 100
- Audio Processing: Default, or Communications for Windows noise suppression, echo cancellation and automatic gain where your device supports it
- Reduce low-frequency noise (High-pass filter): off by default
- Reduce background noise (Noise gate): off by default
- Automatic microphone level (for quiet microphones): on by default
- Count-in before recording and Open folder after recording: off by default
- Destination Folder: by default ChaiChaimee\\xTrack\\recordings inside your NVDA configuration folder

Press OK to save and close, Apply to save and stay in the dialog, or Cancel to discard. Options that do not apply to the chosen mode are disabled.

### Convert Audio

Convert audio files, or the sound of video files, to another format.

1. Select the files and choose Convert Audio.
2. Pick a Profile (Speech, Music, Small for mobile, or your own), or keep Custom.
3. Choose the Output Format: MP3, WAV, FLAC, M4A, OGG, OPUS, M4R, ALAC, or Original audio (no re-encoding).
4. Set Quality, Sample Rate (44.1, 48 or 96 kHz) and Volume (5 to 200 percent).
5. Check Save converted files in a separate subfolder if you want the results in a Converted folder.
6. Press Convert.

Save profile stores your current choices under a name, and Delete profile removes one of your own profiles. Original audio copies the sound without re-encoding, so quality, sample rate and volume are not available.

Example: song.wav converted to MP3 becomes song.mp3. An MP3 converted to MP3 in the same folder becomes song\_converted.mp3.

> Convert Audio replaces an existing file that has the same output name without asking. Check the folder first, or use the separate subfolder. Files that share a name but have different extensions, such as song.wav and song.flac, produce the same output name.

### Extract Audio

Copy the audio out of videos without re-encoding, so the sound quality is unchanged.

1. Select one or more videos and choose Extract Audio.
2. Choose a file, then choose its Audio track. All tracks is offered when a video has more than one.
3. With several files, press Use for all files to apply your choice to the others.
4. Press Extract.

If you do not choose a track, the track marked as default is used. Each result is saved beside its video, in a format that matches the original sound, and existing files are not overwritten. Sound from DVD and Blu-ray sources in PCM form is saved as WAV without loss.

### Convert Video

1. Select the videos and choose Convert Video.
2. Choose the Output Format: MP4, MKV, MOV, AVI or WebM.
3. Choose a Target Size, from Keep Original up to 4K and down to 320x180. Videos are only made smaller, keeping their proportions.
4. Set Sample Rate, Channels and Audio Codec if needed.
5. Optionally save to a separate subfolder.
6. Press Convert.

The picture is copied without re-encoding unless you resize it or choose WebM. Subtitles are not carried over, and existing files are not overwritten.

For long videos, check Convert in 5-minute parts so a long conversion can be continued later. It applies to videos of at least 10 minutes with a constant frame rate that need re-encoding. To continue a stopped job:

1. Select the same video and choose Convert Video.
2. Answer Yes to Continue conversion. Answering No deletes the saved parts and starts over.

### Convert MP3 to MP4

Turn an MP3 into a video with pictures or a plain color, for example to upload a song to a video site.

1. Select an MP3 and choose Convert MP3 to MP4.
2. Press Add Photo to add png, jpg, jpeg or bmp pictures, or leave the list empty and choose a Background Color.
3. With two or more pictures, set Loop Duration (1 to 3600 seconds, default 5). The pictures repeat until the audio ends.
4. For a single picture, the Auto crop images to 16:9 aspect ratio option fits it into a 1920x1080 frame, with black bars where needed.
5. Press Convert. The video is saved beside the MP3. Close the window with Alt+F4 to stop.

### Trim Audio/Video File

Keep only the part you want from one file or many.

1. Select the files and choose Trim Audio/Video File.
2. Choose the Output Type: Audio or Video.
3. Enter Start Time and End Time as seconds, MM:SS or H:MM:SS. For example, 1:30 to 4:00 keeps two and a half minutes.
4. For audio, choose MP3 or WAV and the quality. For video, choose the format and audio options.
5. Use Preview (first 15 seconds) and Preview (end 15 seconds) to check the result.
6. Press Trim.

With several files, check Use the same start and end time for all files; the two times then mean how much to cut from the beginning and from the end of every file.

Enable Fade In/Out (audio output) adds fades. Fade times are positions in the original file and must lie inside the part you keep.

Check Save trimmed files in a separate subfolder to place results in a Trimmed folder with their original names. Existing files are never overwritten. The picture of a video is not re-encoded.

### Merge MP3

Join several tracks into one MP3.

1. Select two or more MP3 files and choose Merge MP3.
2. Choose a Mode: Merge whole tracks, Merge selected sections of tracks, Merge with gap or silence between tracks, or Merge with fade at each section.
3. Arrange the list. The Applications key offers Move Up, Move Down, Delete Track, Add Track and Add Folder.
4. In the section modes, select each track, set Start and End as mm:ss:ff (the last part is hundredths) and use Preview Section.
5. Set the Output Filename, cross-fade, gap, fades and quality as needed.
6. Press Merge. The result is saved in the first selected file's folder.

Whole and section modes can cross-fade tracks (1 to 30 seconds). Copy without re-encoding is faster and is available for whole MP3 tracks without cross-fade.

In modes other than whole tracks, Project Actions lets you save your work and load it later. A project remembers the file list and settings, not the audio itself. Update Project saves your changes to it.

### Split Album By Tracks

Cut one long album file into separate songs at the silences between them.

1. Select the album file and choose Split Album By Tracks. Analysis starts at once.
2. Wait for the number of tracks found.
3. If the result is wrong, adjust the minimum silence, expected number of tracks, silence levels or shortest track, then press Analyze again. You can also use Import CUE sheet.
4. Select each track, rename it in Track title, and use Preview 15 seconds.
5. Press Split.

The songs are saved in a new folder named after the album file, for example 01 - Title.mp3, in the original format with title and track number tags. You can also set how much silence to leave before and after each track.

### Split Track by Silent

Tidy the beginning and ending of songs by trimming or adding silence. It never cuts in the middle of a song.

1. Select one or more audio files and choose Split Track by Silent.
2. Review the list, which says what will be cut or added for each file.
3. Adjust the silence settings if needed. After changing the shortest silence or a level, press Analyze again.
4. Use Preview beginning and Preview ending to check.
5. Press Split.

Results go to a Trimmed folder beside each file. If you check Remove original track, you are asked to confirm, the new file takes the original's place, and the original is sent to the Recycle Bin.

### Split Audio

Divide one file at times you choose.

1. Select one audio file and choose Split Audio.
2. Set Number of tracks (2 to 50).
3. Enter the End Time of each track, in increasing order. Each track starts where the one before it ends.
4. Press Split.

Files are saved beside the original as name\_track01, name\_track02 and so on. Audio after the last end time is left out. Changing the number of tracks resets the times.

### MP3 Gain

Make MP3 and WAV files play at a similar loudness. You can also add files or folders inside the dialog; folders include their subfolders.

1. Choose MP3 Gain and add your files.
2. Set the Normal Volume (40 to 120 dB, default 89).
3. Choose Track Analysis or Album Analysis and press Check.
4. Choose Apply Track Gain or Apply Album Gain and press Apply.

Album Gain gives all files in one folder the same adjustment. Actions apply to every file in the list. After an album analysis, choose Clear Analysis before applying track gain.

By default the results are saved in the same folder as names like song\_gain\_89dB.mp3. You can choose another destination, or keep the original names in a Gain subfolder. Loudness values are close estimates.

### MP3 Quality Modifier

Re-encode MP3 files to make them smaller or change their settings.

1. Choose MP3 Quality Modifier, then use Browse to add files or a folder if needed.
2. Pick a profile, or choose the Bitrate Mode (Average, Constant or Variable) and Rate.
3. Optionally change the channel mode (Joint Stereo, Stereo or Mono) and sample frequency.
4. Press Convert.

Results are saved as name\_modified.mp3, or with their original names in a Modified subfolder. Tags and cover art are kept, and existing files are not overwritten. Example: the Speech profile uses 64 kbps mono.

### Progress and Summary

Trim, Convert Audio, Convert Video, Extract Audio and MP3 Quality Modifier show a progress window with Pause, Resume and Cancel, and speak the progress every 10 percent. A file that fails does not stop the rest.

The summary lists what succeeded and what failed, with Retry failed files, Open output folder and Close.

### Mixdown

Improve or transform the sound of MP3 and WAV files with ready-made presets or your own combination of effects.

1. Choose Mixdown. Selected files are added, or use Browse Files or Browse Folder (subfolders included).
2. Choose a Preset, or keep Custom and check the effects you want.
3. Set Preview start and Preview length, then press Preview. Press Preview Original (A/B) to compare.
4. Press Apply. Every file in the list is processed.
5. Press Close when finished.

Originals are not overwritten. Each result is saved beside its source with a tag, for example song\_vocal.mp3 or song\_custom.mp3. Press Delete to remove entries from the list; the files themselves stay.

Presets: Equalizer by music style (Pop, Rock, Dance / EDM, Hip-Hop, Jazz, Folk / Acoustic, Classical, R&B / Soul, Metal), Flat / Default, Bass Boosted Warmth, Vocal Clarity & Denoise, Cinematic Binaural Space, Dreamy Chorus & Wide, Reversed & Accelerated, Muffled Room, Broadcast Standard, Podcast Clarity, Music Master, and Bass & Treble Boost.

### Mixdown Custom Effects

Move between the effect tabs with Ctrl+Tab. An effect's settings appear when you check it.

- Noise: noise reduction, noise gate, rumble filter, click and crackle or clipping removal, de-esser, silence trimmer
- Tempo and Speed: tempo with or without keeping the pitch, fast-forward or rewind, Nightcore or Slowed
- Equalizer: bass and treble, 3-band parametric, voice clarity, loudness contour, tilt
- Spatial and Panning: mono, stereo and channel swap, binaural, chorus, flanger, phaser, tremolo, vibrato, Haas widening, reverb and echo, room reverb, muffled room, effects mix, auto-pan, timed panning by section
- Dynamics: volume gain, night mode, normalizers, compressor, soft clipper, lo-fi, loudness normalization, limiter
- Creative: telephone, radio or walkie-talkie voice, bass boost, audio enhancer, frequency shift

Preset Actions lets you load, save and delete your own presets, reset all effects, or read a summary of the switched-on effects. Reset Custom Effect clears your settings. xTrack warns you when effects conflict, and remembers your last custom settings.

Example: for a noisy voice memo, check noise reduction and voice clarity, preview it, then apply. Rewind can be applied to files up to 20 minutes long.

### Resize Image

1. Select images and choose Resize Image.
2. Choose the Output folder and Format: JPEG, WEBP, PNG, TIFF, BMP or GIF.
3. Choose the Quality.
4. Wait for the image information to appear, then set Width and Height. With Lock Aspect Ratio on, each image fits within that size.
5. Optionally check Crop Image and enter the pixels to cut from each side.
6. Press Start.

Results are saved as name\_resized. For a single image you can change the file name. Animated images are saved as their first frame.

### Image Info and Video Info

Hear details of a file without opening it. Image Info gives the size in pixels and the DPI. Video Info gives the size, frame rate and file size. With a single file selected, the menu item itself also shows details.

### Downloads, Updates and Network Use

- Audio libraries: if the libraries used for recording (numpy and pyaudiowpatch) are missing when NVDA starts, xTrack downloads them from PyPI into the ChaiChaimee\\bin folder, checks them, and announces the result.
- Updates: once a day, xTrack asks GitHub whether a newer release exists. When one is found, you can choose Update now or Later. This check is skipped for copies installed from the Add-on Store and on secure screens.
- Your audio, video and image files are processed on your own computer.

## Support Me

If this tool has made your life easier, consider fueling the next update with a small donation.

[![Support me](https://img.shields.io/badge/Donate-Support%20Me-blue?style=for-the-badge&logo=stripe)](https://buy.stripe.com/dRm9AU1xQ3Ds22N6VK1VK01)

Your support means the world. Let's build something great together

© 2026 Chai Chaimee NVDA Add-on Released under GNU GPL
