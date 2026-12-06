# Boss Gloss for Home Assistant

See your [Boss Gloss](https://www.bossgloss.fi) car wash plan in Home Assistant, change
your wash program, and see when you last washed the car and whether your car wash is open.

> **Unofficial.** This is not made, endorsed or supported by Boss Gloss. Boss Gloss has no
> public API, so this uses the private one that oma.bossgloss.fi uses. It is undocumented
> and can change or stop working at any time. Use at your own risk.

**Status: early, version 0.1.0. Requires Home Assistant 2025.3 or newer.** It was written
from how oma.bossgloss.fi works, not tested against many accounts. Bug reports with the
Home Assistant log are welcome.

## Install (HACS)

1. HACS → three-dot menu → **Custom repositories** → add this repository, category
   **Integration**.
2. Search for **Boss Gloss**, download it and restart Home Assistant.
3. **Settings → Devices & services → Add integration → Boss Gloss**, then sign in with
   your OmaBossGloss email and password. The customer number is optional: it is the number
   in your oma.bossgloss.fi address (for example `https://oma.bossgloss.fi/53201`). Leave it
   empty to use the first one on the account.

Manual install: copy `custom_components/bossgloss` into your Home Assistant
`custom_components` folder and restart.

Signing in with Google, Apple or an emailed code is not supported: the account needs a
password. You can set one on oma.bossgloss.fi (Forgot password).

## What you get

One **Boss Gloss** device per customer number, with:

| Entity | What it does |
|---|---|
| `select` Wash program | The wash program of your current subscription, from the programs Boss Gloss offers, named in Home Assistant's language. **Choosing another one changes it on your Boss Gloss account**, the same as choosing it on oma.bossgloss.fi. Attributes: the program's description and the license plate |
| `sensor` Plan | Your current wash plan. Attributes: status, price, billing interval, vehicle, agreement end, next plan, and a link to your oma.bossgloss.fi page |
| `sensor` Last wash | When the car was last washed, at which car wash and lane |
| `sensor` Home car wash | The account's home car wash |
| `sensor` Car wash open | Open, Closed, Temporarily closed or Permanently closed for your home car wash. Attributes: opening and closing time, address, map link, height and width limits, and any notice |

### What it changes on your account

Only the wash program, and only when you choose one in the **Wash program** select (or
with `select.select_option` in an automation). Choosing the one that is already set sends
nothing. As on oma.bossgloss.fi, it can only be changed on a subscription that is in use
and has a license plate; otherwise the select is unavailable. Everything else is
read-only: it never changes your plan, home car wash, payment card or profile. To change
those, use oma.bossgloss.fi (the Plan sensor's `portal_url` attribute links to your page).

With several cars (subscriptions) on one customer number, the select changes the one the
Plan sensor shows.

### Control panel

The Optima panel of the [Eberspächer EasyStart Web](https://github.com/Jameshooper/Eberspacher)
integration shows a Car wash card with these entities when both are installed.

## Polling

Every 30 minutes, and right after you change the wash program. The sign-in token is
reused and only renewed when Boss Gloss refuses it. If the password stops working, Home
Assistant asks you to sign in again (**Settings → Devices & services**).

## Privacy

Your Boss Gloss email and password are stored in your own Home Assistant, as with other
cloud integrations, and only sent to customer-api.bossgloss.fi. Diagnostics contain no
email, customer number, vehicle or car wash names.

## Languages

English, Finnish, Swedish and German.

## License

MIT
