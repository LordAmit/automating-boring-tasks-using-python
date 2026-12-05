# No Nonsense Image Viewer/ScreenSaver

No nonsense Image viewer/Screensaver is something I created that

- Can show images in full screen / window mode
- Will scroll through images after a regular, customizable interval
- Will follow some conventions I defined (more coming about that a bit later)
- Help me learn a bit about PySide2
- Allow keyboard based control
- Allows finding the image in file browser
- Delete images

etc.

## Setup

To get started,  start the program with the directory path that contains images. The scenario is like this:

- `<root directory>`
  - landscape
  - portrait

For example:

```sh
/Users/amitseal/git/automating-boring-tasks-using-python/image_in_window_screensaver/venv/bin/python /Users/amitseal/git/automating-boring-tasks-using-python/image_in_window_screensaver/main_window.py --path /Users/amitseal/Pictures/somerandomfolder/
```

So, it is assumed that `somerandomfolder` will contain two directories, landscape and portrait. Only these two directories, and the folders inside them, are read; files directly in `somerandomfolder` and its other folders are left alone. These directories will include images which are landscape and portrait aligned, respectively. I use [this](https://github.com/LordAmit/automating-boring-tasks-using-python/tree/master/image_sort_landscape_portrait/src) for automatic sorting of images.

So, that's the only step of setup. The acceptable image formats are bmp, png and jpg/jpeg. It is assumed that the image files are with proper extensions. This program will crawl through the folders, will create a list in memory that contains images. The list is also saved as an index file in your temp folder, so the next start does not crawl the folders again (see Image index below). You can perform other actions by using keyboard. For example, pressing `p` will toggle slideshow (in current window mode).

## Shortcuts

- `s` = Shuffle images in list
- `Left` or `Backspace` = Previous image
- `Right` or `Space` or `n` = Next image
- `<` or `shift+,` = Previous 10th image
- `>` or `shift+.` = Next 10th image
- `Delete` = Send Current Image to Trash (see Deleted images below)
  
- `f` = Toggle Full screen mode
- `v` = View image in File browser
- `b` = bookmark current image
- `0` = Go to bookmarked image (or the image where the shuffle started)

- `1` = landscape images only
- `2` = portrait images only
- `3` = reset all
- `4` = Go to the 1st Image, in whatever applied sort
- `r` = reverse the current order
- `e` = sort by date (new to old)
- `d` = sort by date (old to new)
- `u` = rescan the folder and rebuild the image index

- `p` = toggle play/pause
- `t` = pomodoro time mode, delay increased to 25 minutes
- `y` = fast mode, delay decreased to 1 second  
- `=` = increase delay by 1 second
- `-` = decrease delay by 1 second
- `+` = increase delay by 10 seconds
- `_` = decrease delay by 10 seconds

Changing the delay shows the new value briefly at the bottom of the window; `p` shows playing/paused the same way.

- `?` = show the keymap as an overlay
- `Esc` = hide the keymap

## Install as a macOS app

`runme.sh` holds the command line for this machine (Python, `--path`, `--start_image`). Edit it first, then:

```sh
make install
```

This builds `Image Viewer.app` in `/Applications`. The app only runs `runme.sh`, so a later edit of `runme.sh` needs no new install. The first start asks for permission to read network volumes if `--path` is on a share. If the share is not mounted, see "Share not mounted" below. `make uninstall` removes the app; `make install INSTALL_DIR=~/Desktop` builds it somewhere else.

## Share not mounted

If the folder given by `--path` cannot be reached at start, the viewer shows a dialog with the path instead of closing. Give the share's address with `--mount_url`, for example `--mount_url smb://server/share`, and the dialog offers to mount it:

- `Mount` mounts the share (macOS may ask for the password) and opens the viewer when the folder appears.
- If the mount fails, or the folder has not appeared after 30 seconds, the dialog comes back with the reason and a `Retry` button.
- `Quit` closes the viewer.

Without `--mount_url` the dialog has `Quit` only.

## Deleted images

`Delete` sends the current image to the system Trash. A network share usually has no Trash. On such a volume the image is moved to a `.viewer_trash` folder inside your `--path` folder instead, next to `landscape` and `portrait`, and a `moved to .viewer_trash` message is shown. Example with `--path /Volumes/share/x/`: `/Volumes/share/x/landscape/a.jpg` goes to `/Volumes/share/x/.viewer_trash/landscape/a.jpg`.

- Nothing is removed for good. To get an image back, move it out of `.viewer_trash` to where it was.
- The viewer never empties `.viewer_trash`. Remove its contents yourself when you want the space back.
- The folder name starts with a dot, so Finder hides it. Press `Cmd+Shift+.` in Finder to see it.
- On a MacBook keyboard the key labelled `delete` is `Backspace` (previous image). `Delete` is `fn+delete`.

## Image index

Crawling a big folder on a network share takes a long time, so the viewer keeps an index of the images (path, modified date, size) in a JSON file under `$TMPDIR/image_in_window_screensaver/`, one file per `--path`. `$TMPDIR` is your user's own temp folder; macOS clears it by itself (on restart, and files left unused for some days), so the index is not kept forever. After it has been cleared, the next start crawls the folder again.

- The first start on a folder crawls it as before and writes the index. The modified dates are then read in the background; until that finishes, `e` and `d` show how many dates are left.
- Later starts read the index and open at once. In the background the viewer checks each folder's modified date and lists again only the folders that changed, then adds new images to the end of the list and removes the ones that are gone.
- A file edited in place keeps its old date in the index. Press `u` to list every folder and read every date again.
- To start from nothing, delete the JSON file.

That's all folks!
