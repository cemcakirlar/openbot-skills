---
name: publish-identity-gate
description: "Prove what a project actually is before it is listed, labelled or published as something: a game, a tool, a demo. Use before adding a repo to a hub, writing a card, choosing a category, or naming a release, because a wrong label survives copy edits and has to be pulled later."
---

# Publish identity gate

A label on a hub is a promise to the visitor. Earn it from the thing itself,
never from the repo name, the folder, or the previous description.

## Why this gate exists

A hub carried a card filed under one category. The thing behind it turned out
to belong to another: it was a static block demo, and the card called it a game.
The card, its package entry and a dependency had to be removed afterwards, and
the page had to be left as its own site.

The cost stayed small only because someone read the page. A wrong label that
ships quietly costs trust, not one line of copy.

## Procedure

1. **Open the thing.** Load the page or the app and look at the first screen
   before writing any text about it.
2. **Read stated intent.** README first line, repo description, package name.
   A name like `blocks` describes a mechanic, not a genre.
3. **Do one loop of the real interaction.** Start it, take one action, watch
   what happens. Interactive content that cannot be started is unverified
   content: say so and stop rather than label it.
4. **Test the label in one sentence:** "X is a *label* because *something I
   observed*." If the evidence is a folder name, a category someone else chose,
   or an assumption, the label fails.
5. **Check the hub's promise.** Does the hub promise this kind of thing? A good
   thing that does not fit belongs on its own page, not as a card that weakens
   the hub's topic.
6. **Classify before you write.** Function, audience and the one-line
   description come from steps 1 to 4. Copy, icons and screenshots follow the
   verified label, never the other way round.
7. **Re-check at publish.** Confirm the card text, the category and the link
   target still describe what the page does now, not what it did when the card
   was drafted.

## Constraints

- Never reuse a pull request title, a changelog line or an older card as the
  description of a new entry.
- Reclassification belongs to whoever owns the hub. Report "this is X, listed
  as Y" and wait; do not relabel silently.
- Do not fill a grid with a placeholder card to look complete. An absent card
  is honest.
- A working link is not evidence of function. Availability and identity are
  separate checks.

## Done means

Every entry can be traced to one observed sentence, the owner has seen any
mismatch you found, and nothing is published under a label that only an
assumption supports.
