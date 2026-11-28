---
name: distrobox
description: "Persistent per-project distrobox container (Fedora toolbox default, optional --root/systemd) to build and test code isolated from the host. Use for: \"run this in a sandbox\", \"test in a container\", \"I need systemd to test this\", /distrobox."
allowed-tools:
  - Bash
  - Read
  - AskUserQuestion
metadata:
  version: "0.1.1"
---

# distrobox

Persistent per-project distrobox for building/testing system-level or
host-risky code. Own HOME, systemd, host dep caches mounted so it stays fast.
Kept between runs; destroyed on request.

## Trigger

User says: "run/test this in a sandbox", "isolated environment", "distrobox",
"I need systemd", "don't run that on my host", or `/distrobox`.
`/distrobox clean` → skip to step 6 (destroy).

## Workflow

1. **Derive names** from the project cwd:

   ```bash
   PROJ_DIR="$PWD"
   NAME="sbx-$(basename "$PROJ_DIR")-$(printf %s "$PROJ_DIR" | sha1sum | cut -c1-6)"
   HOME_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/sandbox-homes/$NAME"
   IMAGE="registry.fedoraproject.org/fedora-toolbox:45"   # host is Fedora; use ubuntu-toolbox:24.04 only if the user wants apt
   ```

   Stable per project dir, so re-runs reuse the same container.

2. **Ask once** (single `AskUserQuestion`):
   - **Rootful?** Needed for raw sockets / ICMP (`traceroute`, `ping`, `nmap`),
     netns, iptables, real systemd services. Default: rootless. Rootful = `--root`.
   - Extra `host:container` volumes (default none).
   - Optional: user-given name (e.g. `sbx-traceroute`) overrides `$NAME`.

3. **Create** (skip if `distrobox list` already shows `$NAME`). Set
   `ROOT="--root"` if rootful, else `ROOT=""`. `--root` needs sudo/pkexec, which
   the agent cannot answer: **print the command and ask the user to run it in
   their terminal**, then continue once `distrobox list $ROOT` shows `$NAME`.

   ```bash
   mkdir -p "$HOME_DIR"
   distrobox create $ROOT \
     --name "$NAME" --image "$IMAGE" --yes \
     --home "$HOME_DIR" \
     --volume "$PROJ_DIR:/opt/$(basename "$PROJ_DIR"):rw" \
     --absolutely-disable-root-password-i-am-really-positively-sure
   # add --init --additional-packages "systemd" ONLY if the test needs systemd as PID 1
   # add one --volume per extra pair; dep caches (pip/npm/cargo/go) only if the stack uses them
   ```

   Install tools after creation (fedora: `dnf`, ubuntu: `apt`), e.g.
   `distrobox enter $ROOT "$NAME" -- sudo dnf install -y traceroute`.

4. **Hand the sandbox to yourself / subagents**: always use the exact prefix
   (include `--root` when rootful) and pass it verbatim in briefs:

   ```bash
   SBX="distrobox enter $ROOT $NAME --"
   $SBX bash -lc 'cd /opt/<basename> && <commands>'
   ```

   Tell the user the name and whether it is rootful.

5. **Report** stdout/exit codes back.

6. **Clean up** only on request (`/distrobox clean`). Use the same `$ROOT`:

   ```bash
   distrobox rm $ROOT -f "$NAME"
   rm -rf "$HOME_DIR"
   ```

## Notes

- Rootless and rootful containers are separate: `distrobox list/enter/rm` need `--root` to see rootful ones.
- First `create` with a fresh image pulls ~500MB — warn the user it may take a minute.
- The project is mounted, not copied: writes inside the container hit real files.
  If the commands are destructive, mount `:ro` or `git stash` first.
- `--init` needs `podman` ≥ 4.x on the host (Fedora default is fine).
- Dep caches are *shared with the host*, not just persisted — a `pip install` in
  the sandbox warms the cache for host builds too. Isolation is process/FS/init,
  not download history. If the user wants caches isolated as well, point the
  `--volume` sources at dirs under `$HOME_DIR` instead.
- Container HOME (`$HOME_DIR`) survives between runs but is wiped on cleanup;
  anything worth keeping goes in the mounted project or an explicit extra volume.
- Path inside the container is `/opt/<basename>`, not the host path — build configs
  with absolute host paths baked in will break.
