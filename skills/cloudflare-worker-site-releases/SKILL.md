---
name: cloudflare-worker-site-releases
description: "Ship a static site or game hub that runs on a Cloudflare Worker with a version, a changelog and a git tag that agree, verify the custom domain and every route in a real browser, and roll back in one command when the release is wrong. Use when a Worker-hosted site is published, updated after a cache-related bug, or has to be reverted."
---

# Cloudflare Worker site releases

Outcome: the custom domain serves the new version on every route, the footer
version, the changelog and the git tag name the same commit, and the previous
release can be restored with one command.

## When to use

- A site or hub that runs on a Cloudflare Worker gets a release.
- A user reports stale files, a missing page or a dynamic import error after a
  deploy.
- Not for the first local build of a site that has never been deployed. That is
  a build, and the release starts when it deploys.

## Procedure

1. **Prepare a scratch clone.** Make one with `python3 scripts/scratch.py new`
   from this skill's folder; it creates
   `<Shared>/openbot-config/skills/cloudflare-worker-site-releases/temp/<run>/`
   and prints the path (never an operating system temp folder, a user cache
   folder or a fixed path outside the shared root; if the root is missing or
   ambiguous, answer with `--shared-root <Shared path>`). Clone the repository
   into that folder, install the dependencies there, and check that the branch
   is clean. A dirty tree hides which change went live. The durable record is
   the repository; the scratch clone is a workbench.
2. **Read the target and the address.** Open `wrangler.jsonc` and note `name`,
   `routes` or `custom_domain`, then read the scripts in `package.json`. When no
   custom domain is defined, ask the owner for the address and for explicit
   publish approval before deploying. A new subdomain needs extra API rights;
   when that right is refused, fall back to the `workers.dev` address with the
   owner's agreement. Do not attach the domain by hand in the panel: keep it in
   `wrangler.jsonc` so every release rebinds it itself.
3. **Raise the version.** Bump `version` in `package.json` with semver on every
   release that changes files. The service worker cache name and the version
   line in the footer come from that value, so shipping the same version can
   keep serving old files. Update `CHANGELOG.md` in Keep a Changelog form:
   newest version on top, with `Added`, `Changed`, `Fixed` and `Removed`
   headings.
4. **Verify locally.** Run the build, the type check and the tests when they
   exist. Do not deploy over a red build to see what happens. Remove any old
   address or old brand that survives in the output.
5. **Update the service worker.** Use `self.skipWaiting()` on install,
   `self.clients.claim()` on activate, and delete the old caches. Reload the page
   once when the new version changes the controller. Skipped, the old worker
   keeps the old chunks and a dynamic import fails with `Failed to fetch
   dynamically imported module` until the visitor clears the cache.
6. **Commit the change.** `git add -A`, then `git commit` with a message that
   says what the change does, not the version number. It is the first place to
   read when a release has to be undone.
7. **Deploy.** Run `pnpm deploy` from the repository root; the script should
   build first and then call `wrangler deploy`. Resolve `CLOUDFLARE_API_TOKEN`
   through the standard secret flow: call `openbot.list_api_keys` and use the
   saved vault entry when it exists; otherwise use `CLOUDFLARE_API_TOKEN` from
   the environment when it is already set; otherwise call
   `openbot.request_api_key` so the owner enters it in the secure form and
   OpenBot saves it in the vault, or call `openbot.save_api_key` at once if the
   owner pastes it into chat. Read `CLOUDFLARE_ACCOUNT_ID` from the environment
   or ask the owner for it. Pass both only in the environment of the single
   deploy command, never in a repository file or the shell history. With no
   token and the owner's agreement, `wrangler login` is the browser fallback.
   The first deploy has no previous release to return to, so it needs explicit
   approval, and the right to delete the Worker is agreed with the owner first.
8. **Verify on the live site.** Open the custom domain in a real browser: HTTP
   200, console and network errors, every page and asset path, dynamic imports,
   the footer version, and the old addresses still resolving. On interactive
   pages, click or play for real, and measure canvas or WebGL. A 200 on the home
   page proves nothing about a route; each route and chunk is checked on its own.
   Browser emulation does not prove touch behaviour, so say in the report when
   no real device was tested.
9. **Tag after verification.** Create `git tag -a v<semver> -m '<release>'` and
   push the branch and the tag. The tag marks the commit that was verified, never
   a draft.
10. **Know the way back.** `npx wrangler rollback --name <worker>` restores the
    live copy; `git checkout` on the tag or a revert restores the source.
    Rollback touches the live copy only, so fix both when both are wrong.
11. **Close the record.** Update the changelog, the release board and the
    repository description with the live address, the version and the Cloudflare
    version id. Remove the run folder with `python3 scripts/scratch.py clean
    <run-dir>` in a `finally` step only after the commit and the tag are pushed;
    the clean refuses any path outside this skill's temp root. Deleting it
    earlier loses the work. A crash leftover stays under this skill's `temp/`
    folder and goes with the shared config root.

## Failure paths

- **Deploy succeeds, a route 404s:** the Worker route or the asset path is
  wrong. Read `wrangler.jsonc` and the build output; do not add a redirect to
  hide it.
- **Old files still served:** the version was not raised or the old cache was
  not deleted. Fix both, redeploy, and verify in a fresh browser session.
- **Custom domain does not resolve:** report the exact error and the state of
  the DNS record. Attaching it by hand in the panel is the owner's call.
- **Dynamic import fails only in the browser:** the service worker is serving
  old chunks. Check the cache name against the version before anything else.

## Done means

A short Check/Result table with the live address, the version, the Cloudflare
version id and the verifications actually performed. Anything unverified, above
all real-device behaviour, is named as unverified rather than reported as a
success.
