# Debloat Kit

Review preinstalled apps on Windows and Android, turn off Windows suggestions and manage Android Private DNS. Use the command line or open the local browser interface. Android devices need ADB. Windows features require Windows.

## Install with Python 3.10 or newer

Use [pipx](https://pipx.pypa.io/) to keep the command in its own environment.

```sh
pipx install debloat-kit
debloat --version
debloat ui
```

To update, run `pipx upgrade debloat-kit`. For standalone downloads, see the [download guide](https://deba608.github.io/debloat-kit/download/).

## Preview before removing apps

Run the command for your device. These previews make no changes to installed apps.

```sh
debloat windows plan
debloat android plan
```

Review the recovery method for each app. History records changes, but it cannot recover deleted app data. Some apps require a fresh download.

[Windows guide](https://deba608.github.io/debloat-kit/windows/) · [Android setup](https://deba608.github.io/debloat-kit/android/) · [Source and releases](https://github.com/deba608/debloat-kit)
