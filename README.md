# のすにゃ F-Droid リポジトリ / Nosnya F-Droid repository

[English](#english)

[のすにゃ](https://github.com/kojira/nosnya) の Android 版を、F-Droid アプリで入れて更新するためのリポジトリです。APK は GitHub の release と同じファイルです。

- 登録ページ：https://kojira.github.io/nosnya-fdroid/
- URL：`https://kojira.github.io/nosnya-fdroid/repo`
- 指紋（SHA-256）：`06 23 BA 44 4B 29 FF 28 DA 0A C3 51 C7 ED 56 B9 AC FE 19 40 23 1A B9 F6 7F 4C AA 8C BD C9 19 0E`

### 新しい版を足す

必要なもの：[uv](https://docs.astral.sh/uv/)、[gh](https://cli.github.com/)、Java、Android SDK の build-tools、`~/nosnya-keys/fdroid/` の署名鍵。

1. 変更点を `fdroid/metadata/io.kojira.nosnya/{en-US,ja}/changelogs/<versionCode>.txt` に書く（500 文字まで）。説明文とアンチフィーチャーも、今の版に合っているか見る。
2. `uv run scripts/add-release.py android-v0.4.0`。APK を取得して検査し、一覧に署名して、結果を `public/` に作る。直近 3 つの版が残る。公開はしない。
3. `fdroid/` の変更をコミットして `main` に push する。
4. [公開する](#公開--publish)。

APK は `main` に入れません。`gh-pages` は毎回 1 コミットだけに作り直すので、古い APK が履歴に積もりません。

### 別のパソコンで使う / On another computer

`fdroid/repo/` は git に入っていません。先に、公開中のものから戻します。署名鍵も要ります。
`fdroid/repo/` is not in git. Restore it from the published copy first. You also need the signing key.

```sh
git clone --depth 1 -b gh-pages https://github.com/kojira/nosnya-fdroid /tmp/nosnya-pages
cp -R /tmp/nosnya-pages/repo fdroid/repo
```

署名鍵をなくすと、同じリポジトリとして更新できなくなり、全員に登録し直してもらうことになります。必ず控えを取ってください。
If the signing key is lost, this repository can no longer be updated and everyone has to add a new one. Keep a backup.

### 公開 / Publish

```sh
rm -rf public/.git
git -C public init -q -b gh-pages
git -C public add -Af
git -C public commit -qm "Publish"
git -C public push --force https://github.com/kojira/nosnya-fdroid.git gh-pages
```

初回だけ、GitHub の Settings → Pages で `gh-pages` ブランチの `/ (root)` を選びます。
The first time, choose the `gh-pages` branch and `/ (root)` in Settings → Pages on GitHub.

## English

This repository lets you install and update [Nosnya](https://github.com/kojira/nosnya) for Android with the F-Droid app. The APKs are the same files as in the GitHub releases. The page, URL and fingerprint are listed at the top.

### Add a release

You need [uv](https://docs.astral.sh/uv/), [gh](https://cli.github.com/), Java, the Android SDK build-tools, and the signing key in `~/nosnya-keys/fdroid/`.

1. Write the changes in `fdroid/metadata/io.kojira.nosnya/{en-US,ja}/changelogs/<versionCode>.txt` (up to 500 characters). Check that the description and anti-features still fit the app.
2. Run `uv run scripts/add-release.py android-v0.4.0`. It downloads and checks the APK, signs the index and builds `public/`. The latest 3 versions are kept. Nothing is published.
3. Commit the changes in `fdroid/` and push `main`.
4. [Publish](#公開--publish).

APKs never go into `main`. `gh-pages` is rebuilt as a single commit each time, so old APKs do not pile up in the history.
