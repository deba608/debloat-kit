"""Generate offline shell completions from the bundled catalogs."""

from __future__ import annotations

import re

from .android.catalog import load_catalog as android_catalog
from .android.planner import ANDROID_PROFILES
from .catalog import PROFILES
from .windows.catalog import load_catalog as windows_catalog


def _words() -> dict[str, str]:
    options = {
        "root": "android windows ui completion --help --version",
        "completion": "bash powershell",
        "ui": "--no-browser --help",
    }
    for platform, apps in (("android", android_catalog()), ("windows", windows_catalog())):
        phone = platform == "android"
        common = " --help" + (" --device" if phone else "")
        plan = "--profile --category --only --exclude --from-file" + common
        options[platform] = "doctor scan plan apply restore ads --help"
        options[platform + ":doctor"] = "--help"
        if phone:
            options[platform] = "doctor pair connect scan plan apply restore ads --help"
            options[platform + ":pair"] = options[platform + ":connect"] = "--help"
        options[platform + ":ads"] = "plan apply restore --help"
        for action in ("plan", "apply", "restore"):
            flags = "--json" + common
            if action == "apply":
                flags += " --yes" + (" --replace" if phone else "")
            if phone and action != "restore":
                flags += " --server"
            if not phone and action == "plan":
                flags += " --save --check"
            if not phone:
                flags += " --only"
            if not phone and action in ("plan", "apply"):
                flags += " --from-file"
            options[platform + ":ads:" + action] = flags
        options[platform + ":scan"] = "--all --json" + common
        options[platform + ":plan"] = plan + " --json --save"
        options[platform + ":apply"] = plan + " --dry-run" + ("" if phone else " --yes")
        options[platform + ":preview"] = plan + " --json"
        options[platform + ":restore"] = "--all --backup --list" + common
        options[platform + ":--profile"] = " ".join(sorted(ANDROID_PROFILES if phone else PROFILES))
        options[platform + ":--category"] = " ".join(sorted({app.category for app in apps}))
        options[platform + ":ids"] = " ".join(app.package if phone else app.id for app in apps)
    # Never interpolate shell syntax from catalog data into a sourced script.
    if any(not re.fullmatch(r"[A-Za-z0-9_. +:-]+", value) for value in options.values()):
        raise ValueError("Unsupported shell completion value in catalog")
    return options


_BASH = r"""_debloat_complete() {
    local cur="${COMP_WORDS[COMP_CWORD]}" prev="${COMP_WORDS[COMP_CWORD-1]}"
    local platform="${COMP_WORDS[1]}" key=root words=''
    if (( COMP_CWORD == 2 )); then
        key="$platform"
    elif (( COMP_CWORD > 2 )); then
        case "$prev" in
            --category|--profile) key="$platform:$prev" ;;
            --only|--exclude) key="$platform:ids" ;;
            --device|--server) COMPREPLY=(); return ;;
            --from-file|--save|--backup)
                COMPREPLY=()
                compopt -o filenames 2>/dev/null
                while IFS= read -r words; do COMPREPLY+=("$words"); done < <(compgen -f -- "$cur")
                return ;;
            *) key="$platform:${COMP_WORDS[2]}" ;;
        esac
    fi
    if [[ "${COMP_WORDS[2]}" == "ads" ]] && (( COMP_CWORD > 3 )); then
        key="$platform:ads:${COMP_WORDS[3]}"
    fi
    if [[ "$key" == "$platform:apply" && " ${COMP_WORDS[*]} " == *" --dry-run "* ]]; then
        key="$platform:preview"
    fi
    case "$key" in
@OPTIONS@
    esac
    COMPREPLY=( $(compgen -W "$words" -- "$cur") )
}
complete -F _debloat_complete debloat"""

_POWERSHELL = r"""Register-ArgumentCompleter -Native -CommandName debloat -ScriptBlock {
    param($wordToComplete, $commandAst, $cursorPosition)
    $options = @{
@OPTIONS@
    }
    $tokens = @($commandAst.CommandElements | Where-Object { $_.Extent.EndOffset -le ($cursorPosition - $wordToComplete.Length) })
    $key = 'root'
    if ($tokens.Count -eq 2) {
        $key = $tokens[1].Extent.Text
    } elseif ($tokens.Count -gt 2) {
        $platform = $tokens[1].Extent.Text
        $previous = $tokens[-1].Extent.Text
        $key = $platform + ':' + $tokens[2].Extent.Text
        if ($tokens[2].Extent.Text -eq 'apply' -and $tokens.Extent.Text -contains '--dry-run') {
            $key = $platform + ':preview'
        }
        if ($previous -in '--category','--profile') { $key = $platform + ':' + $previous }
        if ($previous -in '--only','--exclude') { $key = $platform + ':ids' }
        if ($tokens[2].Extent.Text -eq 'ads' -and $tokens.Count -gt 3) {
            $key = $platform + ':ads:' + $tokens[3].Extent.Text
        }
        if ($previous -in '--device','--server') { return }
        if ($previous -in '--from-file','--save','--backup') {
            return [System.Management.Automation.CompletionCompleters]::CompleteFilename($wordToComplete)
        }
    }
    if ($options.ContainsKey($key)) {
        $options[$key].Split(' ') | Where-Object { $_.StartsWith($wordToComplete, [StringComparison]::OrdinalIgnoreCase) }
    }
}"""


def script(shell: str) -> str:
    if shell == "bash":
        template, row = _BASH, "        {key}) words='{value}' ;;"
    else:
        template, row = _POWERSHELL, "        '{key}' = '{value}'"
    return template.replace("@OPTIONS@", "\n".join(row.format(key=k, value=v) for k, v in _words().items()))
