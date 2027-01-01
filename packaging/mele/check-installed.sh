#!/bin/bash
# Run as the installation user on Ubuntu after install or upgrade.
set -euo pipefail

[[ "$EUID" != 0 ]] || { echo "Run as the PINS user" >&2; exit 1; }
for path in .local .local/share .local/share/NINA .config .config/NINA; do
  [[ -d "$HOME/$path" && -w "$HOME/$path" && -x "$HOME/$path" ]] ||
    { echo "Cannot use $HOME/$path" >&2; exit 1; }
done

deps="$(dpkg-query -W -f='${Depends}' pins)"
for dep in libhidapi-dev libraw-dev libcfitsio-dev libgphoto2-dev indi-bin; do
  grep -qw "$dep" <<< "$deps"
done

grep -Fxq 'activate-noawait ldconfig' "$(dpkg-query --control-path libindi1 triggers)"
links=0
while read -r file; do
  if [[ "$file" == *.so.* && -L "$file" ]]; then
    [[ -f "$file" ]] || { echo "Dangling link: $file" >&2; exit 1; }
    ((links+=1))
  fi
done < <(dpkg-query -L libindi1)
((links > 0))
if dpkg-query -L indi-bin | grep -E '/lib[^/]*\.so\.'; then
  echo "Versioned libraries must belong to libindi1" >&2
  exit 1
fi
echo "MeLE installation checks passed ($links library links)"
