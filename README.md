# Chat list render check on Linux

This checks the chat list in a running TelegramHost using Telegram’s own offline sample. The files are for the reviewer’s build only. The change to Telegram has no counters or extra logging.

Run from the root of `TelegramMessenger/telegram-macos`, with this folder outside the source checkout. Set `probe` to this folder's absolute path. Use Ubuntu with Xvfb, xauth, Python 3, FFmpeg and the build dependencies of the app. Each run creates a new temporary profile and uses a private X display. The two offline chats contain 300 messages each. The check leaves the list visible while the stress driver edits the last message ten times per second.

## Count render passes in Debug

Use two separate checkouts or worktrees. On clean `45210e3d`, apply `before.patch`. On the branch with the fix, apply `after.patch`. Both patches only instrument the delta path. Set `engine` to the staged engine folder. Build the client, then set `app` to the resulting Telegram executable.

```sh
git apply --check "$probe/before.patch"
git apply "$probe/before.patch"
python3 -B packages/TelegramHost/build.py --jobs 3 --engine "$engine"
app="$PWD/packages/TelegramHost/.build/out/Products/Debug-linux-aarch64/Telegram"
xvfb-run -a -s '-screen 0 1280x900x24 -nolisten tcp' python3 -B "$probe/check_list.py" "$app" clipped --check-passes
xvfb-run -a -s '-screen 0 1280x900x24 -nolisten tcp' python3 -B "$probe/check_list.py" "$app" short --check-passes
```

Use `after.patch` in both git commands for the second build. The first command with `clipped` should fail on the original code and pass on the fixed code. Edits change the suffix beyond the list preview. The stress chat also inserts a new message every three seconds, so some passes should remain. The `short` control changes the visible text on every edit and should pass on both builds.

The counters record the difference in `LoomView.renderPasses` around the call to `finishRowUpdate`. A candidate has no row operations, pending work, scroll request, held position or collapse. In the last complete log samples of my original Debug runs the values were

| Build | Fixture | Row updates | Empty candidates | Candidate passes | Total passes |
| --- | --- | ---: | ---: | ---: | ---: |
| Original | clipped | 126 | 122 | 122 | 126 |
| Fixed | clipped | 128 | 124 | 0 | 4 |
| Original | short | 108 | 0 | 0 | 108 |
| Fixed | short | 127 | 0 | 0 | 127 |

Expect different counts with different elapsed times. Compare the candidate and active pass counts within each run. The script turns off live editing to isolate list updates. The original diagnostic builds had live editing enabled.

## Compare CPU use in Release

Build both versions without either diagnostic patch. The sample account flag is needed in Release.

```sh
python3 -B packages/TelegramHost/build.py --jobs 3 --configuration release --sample-account --engine "$engine"
app="$PWD/packages/TelegramHost/.build/out/Products/Release-linux-aarch64/Telegram"
xvfb-run -a -s '-screen 0 1280x900x24 -nolisten tcp' python3 -B "$probe/check_list.py" "$app" clipped --night --seconds 7
```

Repeat with `short`, then with `clipped --rate 100 --seconds 6`. Interleave original and fixed runs on the same machine. The script reads Linux process and main thread CPU ticks in one quiet window and two windows with arrivals. 100% is one logical core. To reuse media, pass `--media` followed by a stress-chat seed directory containing `stress-v2`. The test copies those files to its private directory.

AI-assisted test and measurements.
