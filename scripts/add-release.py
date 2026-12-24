#!/usr/bin/env python3
"""Add a Nosnya Android release to the F-Droid repository and build public/.

    uv run scripts/add-release.py android-v0.3.0

Downloads the APK from the GitHub release, checks its hash, signer and version,
updates and signs the index, then checks the result. Everything is built in
build/ and moved into place only when all checks pass. It never publishes.
"""
import argparse
import fcntl
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import qrcode
import qrcode.image.svg
from fdroidserver import common, index
from ruamel.yaml import YAML

ROOT = Path(__file__).resolve().parent.parent
FDROID = ROOT / "fdroid"
BUILD = ROOT / "build"
PUBLIC = ROOT / "public"
KEYS = Path.home() / "nosnya-keys/fdroid"

SOURCE = "kojira/nosnya"
PACKAGE = "io.kojira.nosnya"
KEEP = 3
LOCALES = ("en-US", "ja")
REPO_URL = "https://kojira.github.io/nosnya-fdroid/repo"
# certificate that signs the Nosnya APKs
APK_SIGNER = "fc82bea9724e46781eb3e53df5a400883a2260fa132a4c7bcc6fd836f0653e88"
# certificate that signs this repository's index
INDEX_SIGNER = "0623ba444b29ff28da0ac351c7ed56b9acfe1940231ab9f67f4caa8cbdc9190e"

yaml = YAML()
yaml.width = 4096
yaml.indent(mapping=2, sequence=4, offset=2)


def check(ok, message):
    if not ok:
        sys.exit(f"error: {message}")


def run(*args, secret=None, **kwargs):
    p = subprocess.run([str(a) for a in args], capture_output=True, text=True, **kwargs)
    out = p.stdout + p.stderr
    if secret and secret in out:
        sys.exit(f"error: {args[1]} printed a secret; its output is not shown")
    check(p.returncode == 0, f"{Path(str(args[0])).name} {args[1]} failed:\n{out}")
    return p.stdout


def sha256(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def build_tool(name):
    sdk = Path(os.environ["ANDROID_HOME"])
    tools = [p for p in sdk.glob(f"build-tools/*/{name}") if re.fullmatch(r"[\d.]+", p.parent.name)]
    check(tools, f"{name} not found in {sdk}/build-tools")
    return max(tools, key=lambda p: [int(n) for n in p.parent.name.split(".")])


def inspect_apk(apk):
    """(versionName, versionCode) of an APK that is Nosnya and signed with its key."""
    out = run(build_tool("apksigner"), "verify", "--verbose", "--print-certs", apk)
    signers = re.findall(r"certificate SHA-256 digest: (\w+)", out)
    check(signers == [APK_SIGNER], f"{apk.name}: unexpected signer {signers}")
    badging = run(build_tool("aapt2"), "dump", "badging", apk)
    m = re.match(r"package: name='([^']+)' versionCode='(\d+)' versionName='([^']+)'", badging)
    check(m and m[1] == PACKAGE, f"{apk.name}: not {PACKAGE}")
    check("application-debuggable" not in badging, f"{apk.name}: debuggable build")
    return m[3], int(m[2])


def fetch(tag, into):
    """Download and check the APK of a release; returns its build entry."""
    m = re.fullmatch(r"android-v(\d+(?:\.\d+)+)", tag)
    check(m, f"tag must look like android-v0.3.0, not {tag}")
    release = json.loads(run("gh", "api", f"repos/{SOURCE}/releases/tags/{tag}"))
    check(not release["draft"], f"{tag} is a draft")
    apks = [a for a in release["assets"] if a["name"].endswith(".apk")]
    check(len(apks) == 1, f"{tag}: expected one APK, found {len(apks)}")
    name = apks[0]["name"]
    into.mkdir(parents=True)
    run("gh", "release", "download", tag, "-R", SOURCE, "-D", into, "-p", name, "-p", name + ".sha256")
    apk = into / name
    digest = sha256(apk)
    check(apks[0].get("digest") == f"sha256:{digest}", f"{name}: hash differs from GitHub's")
    check((into / (name + ".sha256")).read_text().split()[0] == digest, f"{name}: hash differs from the .sha256 file")

    version, code = inspect_apk(apk)
    check(version == m[1], f"{tag}: the APK says {version}")
    gradle = run("gh", "api", "-H", "Accept: application/vnd.github.raw",
                 f"repos/{SOURCE}/contents/android/app/build.gradle.kts?ref={tag}")
    want = re.search(r"\bversionCode = (\d+)", gradle)
    check(want and int(want[1]) == code, f"{tag}: versionCode {code} differs from the source")
    commit = json.loads(run("gh", "api", f"repos/{SOURCE}/commits/{tag}"))["sha"]
    return apk, {"versionName": version, "versionCode": code, "commit": commit}


def check_texts(meta, code):
    limits = {"name.txt": 50, "summary.txt": 80, "description.txt": 4000, f"changelogs/{code}.txt": 500}
    for locale in LOCALES:
        for name, limit in limits.items():
            path = meta / PACKAGE / locale / name
            check(path.is_file(), f"write {path.relative_to(BUILD / 'work')} (under fdroid/) first")
            check(0 < len(path.read_text().strip()) <= limit, f"{path.name} ({locale}): 1 to {limit} characters")


def update_index(work):
    password = (KEYS / "index.pass").read_text().strip()
    env = os.environ | {"FDROID_KEY_STORE_PASS": password}
    run(Path(sys.executable).with_name("fdroid"), "update", cwd=work, env=env, secret=password)


def make_public(repo, into):
    shutil.copytree(repo, into / "repo", ignore=shutil.ignore_patterns("status", "index.html", "index.png", "index.css"))
    link = f"{REPO_URL}?fingerprint={INDEX_SIGNER.upper()}"
    image = qrcode.make(link, image_factory=qrcode.image.svg.SvgPathFillImage, border=4)
    image.save(into / "qr.svg")
    page = (ROOT / "site/index.html").read_text()
    groups = " ".join(re.findall("..", INDEX_SIGNER.upper()))
    for key, value in {
        "{{URL}}": REPO_URL,
        "{{APP_LINK}}": link.replace("https://", "fdroidrepos://"),
        "{{FINGERPRINT}}": groups,
    }.items():
        check(key in page, f"site/index.html lacks {key}")
        page = page.replace(key, value)
    (into / "index.html").write_text(page)
    shutil.copy(ROOT / "site/repo.html", into / "repo/index.html")
    # GitHub Pages: serve the files as they are
    (into / ".nojekyll").touch()


def listed_files(node):
    """Every file entry (name and sha256) in index-v2."""
    if isinstance(node, dict):
        if isinstance(node.get("name"), str) and "sha256" in node:
            yield node
        node = list(node.values())
    if isinstance(node, list):
        for value in node:
            yield from listed_files(value)


def verify(public, builds):
    """Check public/ the way a client would, then look for secrets."""
    repo = public / "repo"
    common.get_config()  # finds jarsigner / apksigner
    entry, _, _ = index.get_index_from_jar(str(repo / "entry.jar"), INDEX_SIGNER)
    index.get_index_from_jar(str(repo / "index-v1.jar"), INDEX_SIGNER, allow_deprecated=True)
    v2 = repo / entry["index"]["name"].lstrip("/")
    check(sha256(v2) == entry["index"]["sha256"], "index-v2.json differs from the signed hash")
    data = json.loads(v2.read_text())
    check(data["repo"]["address"] == REPO_URL, "wrong repository address")
    check(set(data["packages"]) == {PACKAGE}, f"packages: {list(data['packages'])}")

    for f in listed_files(data):
        path = repo / f["name"].lstrip("/")
        check(path.is_file(), f"{f['name']} is in the index but missing")
        check(sha256(path) == f["sha256"], f"{f['name']} differs from the index")

    package = data["packages"][PACKAGE]
    for field in ("name", "summary", "description"):
        check(set(LOCALES) <= set(package["metadata"][field]), f"{field}: a language is missing")
    check(package["metadata"].get("icon"), "no icon")
    versions = sorted(package["versions"].values(), key=lambda v: -v["manifest"]["versionCode"])
    listed = [(v["manifest"]["versionName"], v["manifest"]["versionCode"]) for v in versions]
    check(listed == [(b["versionName"], b["versionCode"]) for b in builds], f"versions in the index: {listed}")
    for v in versions:
        apk = repo / v["file"]["name"].lstrip("/")
        check(sha256(apk) == v["file"]["sha256"], f"{apk.name} differs from the index")
        check(v["manifest"]["signer"]["sha256"] == [APK_SIGNER], f"{apk.name}: wrong signer in the index")
        check(inspect_apk(apk) == (v["manifest"]["versionName"], v["manifest"]["versionCode"]), f"{apk.name}: wrong version")
        check(set(LOCALES) <= set(v.get("whatsNew", {})), f"{apk.name}: changelog missing")
    check(len(list(repo.glob("*.apk"))) == len(versions), "an APK is not in the index")

    secrets = [(KEYS / "index.pass").read_bytes().strip(), (KEYS / "index.p12").read_bytes()]
    tracked = run("git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", cwd=ROOT).split("\0")
    for path in [p for p in public.rglob("*") if p.is_file()] + [ROOT / p for p in tracked if p]:
        if path.is_file():
            content = path.read_bytes()
            check(path.suffix not in (".p12", ".jks", ".pass", ".key"), f"key file: {path}")
            check(not any(s in content for s in secrets), f"secret found in {path}")
            check(b"PRIVATE KEY-----" not in content or path.samefile(__file__), f"private key in {path}")
            if path.suffix == ".jar":
                with zipfile.ZipFile(path) as jar:
                    check(not any(s in jar.read(n) for n in jar.namelist() for s in secrets), f"secret found in {path}")


def replace(new, old):
    aside = BUILD / f"old-{old.name}"
    if old.exists():
        old.rename(aside)
    new.rename(old)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("tag", help="release tag, for example android-v0.3.0")
    tag = parser.parse_args().tag
    check(sys.platform != "win32" and (KEYS / "index.p12").is_file(), f"signing key not found in {KEYS}")

    # fdroidserver finds apksigner through this too
    os.environ.setdefault("ANDROID_HOME", str(Path.home() / "Library/Android/sdk"))

    lock = open(ROOT / ".venv/add-release.lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        sys.exit("error: already running")

    shutil.rmtree(BUILD, ignore_errors=True)
    work = BUILD / "work"
    shutil.copytree(FDROID, work)
    repo = work / "repo"
    repo.mkdir(exist_ok=True)
    # fdroid update copies the images again; with old copies present it lists names it then deletes
    shutil.rmtree(repo / PACKAGE, ignore_errors=True)
    (work / "config.yml").chmod(0o600)

    apk, entry = fetch(tag, BUILD / "download")
    target = repo / f"{PACKAGE}_{entry['versionCode']}.apk"
    check(not target.exists() or sha256(target) == sha256(apk),
          f"versionCode {entry['versionCode']} is already listed with a different APK")
    shutil.copy(apk, target)

    # the newest KEEP versions stay, newest last as fdroidserver expects
    meta_file = work / "metadata" / f"{PACKAGE}.yml"
    meta = yaml.load(meta_file)
    known = {b["versionCode"]: dict(b) for b in meta.get("Builds", [])}
    known[entry["versionCode"]] = entry
    keep = sorted(known)[-KEEP:]
    check(entry["versionCode"] in keep, f"{tag} is older than the {KEEP} versions kept")
    for code in keep:
        check((repo / f"{PACKAGE}_{code}.apk").exists(),
              f"the APK of {known[code]['versionName']} is missing; see 'On another computer' in README.md")
        check_texts(work / "metadata", code)
    for old in repo.glob("*.apk"):
        if old.name not in {f"{PACKAGE}_{c}.apk" for c in keep}:
            old.unlink()
    meta["Builds"] = [known[c] for c in keep]
    meta["CurrentVersion"] = known[keep[-1]]["versionName"]
    meta["CurrentVersionCode"] = keep[-1]
    yaml.dump(meta, meta_file)

    update_index(work)
    make_public(repo, BUILD / "public")
    verify(BUILD / "public", [known[c] for c in reversed(keep)])

    replace(repo, FDROID / "repo")
    replace(BUILD / "public", PUBLIC)
    shutil.copy(meta_file, FDROID / "metadata" / meta_file.name)
    shutil.rmtree(BUILD)
    print("versions:", ", ".join(f"{known[c]['versionName']} ({c})" for c in reversed(keep)))
    print("index fingerprint:", INDEX_SIGNER)
    print("ready in public/ (not published)")


if __name__ == "__main__":
    main()
