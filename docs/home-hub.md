# The hub at home

Researched on 29 December 2026. Nothing in this file has been done yet with a real hub: it is a plan from the makers' documentation, tried only as far as the virtual home allows. Prices are from that day unless another date is given; look again before you buy.

## What it is for
A small machine at home that is always on and runs Home Assistant. It switches the lights and the air conditioner by itself, also when the office, the server or the internet is down. Jarvis, on the server in the office, calls it over Tailscale (your private network between your own devices). No port is opened at home.

```mermaid
flowchart LR
  subgraph office
    jarvis[Jarvis]
  end
  subgraph home
    hub[Home Assistant]
    devices[bulbs, plugs, infrared]
    switches[wall switches]
    phone[the app on the iPhone]
  end
  jarvis -->|"Tailscale; may be slow or broken"| hub
  phone --> hub
  hub --> devices
  switches --> devices
```

## Which machine

| Machine | Costs now | Draws | Good | Bad |
|---|---|---|---|---|
| **An old laptop** (64-bit Intel or AMD, about 2015 or later) | ₹0 | Not measured. Expect 5 to 15 W idle with the lid closed (estimate); a metering plug tells you | **Start here.** Its battery carries it through short power cuts | The [disk is erased](https://www.home-assistant.io/installation/generic-x86-64/). An old, swollen battery is a fire risk: look at it first, and replace or remove it |
| **A Mac with Apple silicon** | ₹0 | Not measured | Good for trying it out this evening | Runs in a virtual machine, and [only while the Mac is on and you are signed in](https://www.home-assistant.io/installation/macos/). Intel Macs cannot do it this way |
| **Home Assistant Green** | [₹14,017 with tax at ElectronicsComp](https://www.electronicscomp.com/home-assistant-green), 3 in stock | [1.7 W idle, 3 W busy](https://www.home-assistant.io/green/) | Ready to use, silent, the least work | No battery |
| **Raspberry Pi 5, 4 GB** | [₹13,455 at Robocraze](https://robocraze.com/products/raspberry-pi-5-4gb), in stock, board only | [3 to 4 W idle](https://www.cnx-software.com/2024/04/29/raspberry-pi-5-intel-n100-mini-pc-comparison-features-benchmarks-price/) | | With power supply, case and storage it costs more than the Green, which does the same. Search engines still show ₹5,799: that is an old price |
| **Mini PC with Intel N100** | No current price in India found | [7.5 to 10 W idle](https://www.cnx-software.com/2024/04/29/raspberry-pi-5-intel-n100-mini-pc-comparison-features-benchmarks-price/) | Room for more, such as cameras | More than this needs |

What it costs to run: one watt all year is 8.8 kWh, about ₹70 at ₹8 per kWh (assumed; see your bill). The Green costs about ₹120 to ₹200 a year, a laptop at 10 W about ₹700.

**Advice.** Use the old laptop for a month. If the home hub is used daily, buy the Green then: the laptop's extra power never pays for it, but quiet and reliable may.

Give the router and the hub the same inverter or small battery. Without the router the phone does not reach the hub.

## The evening (about two hours, without the devices)

### 1. Install (30 minutes)
1. On your Mac, download the Home Assistant Installer from the [installation page](https://www.home-assistant.io/installation/).
2. Old laptop: in its BIOS switch **UEFI on, Secure Boot off, start from USB on**. Let the installer write a USB stick (4 GB or more). Start the laptop from it, check the name and size of the disk twice, and choose *Erase and install*. Use a network cable: the USB way needs one.
   Green: plug in cable and power.
3. After some minutes open `http://homeassistant.local`. A new installation of version 2026.8 or later answers on [port 80, an older one and Docker on 8123](https://www.home-assistant.io/integrations/http/). Then the address is `http://homeassistant.local:8123`.
4. Make your own user. Give it a long password: it is the key to the home.
5. A laptop goes to sleep when the lid closes. Whether Home Assistant OS ignores the lid on your model is something to test: close it, wait five minutes, open the page on the phone. If it sleeps, leave the lid open.

### 2. Tailscale (15 minutes)
1. *Settings → Apps → App store*, search *Tailscale*, install, switch on *Watchdog*, start, open its page and [sign in](https://github.com/hassio-addons/app-tailscale/blob/main/tailscale/DOCS.md) with the account that the server uses. It is free for personal use.
2. In the Tailscale admin console: note the full name (`homeassistant.SOMETHING.ts.net`), and **switch off key expiry** for this device. Otherwise it drops out after 180 days, and you notice in the office.
3. Leave *Funnel* off. It would put the hub on the public internet.
4. Better than nothing between your devices and everything: an access rule that lets the server reach only the hub's web port.
5. Install Tailscale and the Home Assistant app on the iPhone, switch Wi-Fi off and open the hub.

### 3. Backups (10 minutes)
1. *Settings → System → Backups*: switch on automatic backups, daily, keep 7.
2. **Download the emergency kit** and keep it outside the hub, for example in your password manager. [Without its key no backup can be read](https://home-assistant.io/more-info/backup-emergency-kit).
3. A backup that lies only on the hub is lost with it. Add a second place: a network folder on another machine (*Settings → System → Storage*), or one of the cloud integrations offered there.
4. Once, now: restore a backup. The easiest test is the virtual machine on the Mac.

### 4. Updates
Once a month, not on the first day of a new version, and with time to look afterwards: read *breaking changes* in the release notes, let it make the backup it offers, update, say three commands. If something is wrong, restore that backup. Never update from the office. Jarvis was tested with 2026.12.3.

### 5. Devices
Add one device, name it, use it for a day, add the next. Give each the id that stands in [home/house.toml](../home/house.toml): the device `desk_lamp` must be `light.desk_lamp` in Home Assistant (*device → settings → entity ID*). Take out of the file what you do not have, and run `./check`.

### 6. The hub's own sentences
So that simple commands work without the office.
1. On the server: `PYTHONPATH=src python3 -m jarvis hub-files ~/hub-files`.
2. Copy both folders in there into the configuration folder of the hub (the app *File editor* or *Samba share* does it).
3. In its `configuration.yaml`:
   ```yaml
   homeassistant:
     packages: !include_dir_named packages
   ```
4. *Developer tools → Check configuration*, then restart.
5. *Settings → Voice assistants → Expose*: **take every device out, and switch off "expose new entities"**. This is not a detail. Home Assistant's built-in sentences guess: in our test "switch off everything except the fan" switched off the fan, and "every evening at seven turn on the balcony light" switched it on at once. With nothing exposed only our sentences work, and there was no wrong action.
6. Try them under *Developer tools → Assist*, then from the iPhone with the Home Assistant app ([Assist on Apple devices](https://www.home-assistant.io/voice_control/apple)). Not tried by us: whether the phone turns speech into text without the internet.

After a change in `house.toml`, copy the two folders again.

### 7. Let Jarvis in
1. On the hub make a second user, `jarvis`, **not** an administrator, and allow it to log in from outside the local network. Log in as this user and make a *long-lived access token* at the bottom of its profile page (*Security*). Home Assistant shows it once.
2. On the server, without the token appearing on the screen or in the shell's history:
   ```bash
   cd ~/local-ai/private/jarvis-home
   (umask 077; read -rs KEY; printf '%s\n' "$KEY" > hub.key)      # paste, then Enter
   cat > settings.toml <<'EOF'
   hub = "http://homeassistant.SOMETHING.ts.net"      # add :8123 if that is its port
   token_file = "hub.key"
   EOF
   ```
   `http` is enough here: Tailscale encrypts everything between the two machines.
3. `PYTHONPATH=src python3 -m jarvis say "is the fan on"`.

Home Assistant has no finer rights in its settings: whoever holds this key can switch **everything** the hub knows. That is why no lock, no gate, no geyser and no heater goes on this hub in the first version. To take the key back, delete it in the user's profile.

### 8. Prove it
| Do this | It must |
|---|---|
| Pull the internet cable of the router | Switches, app at home and the hub's sentences still work. Jarvis says "I cannot reach your home right now" |
| Say a command while the cable is out, plug it in again | Nothing happens later by itself |
| Switch the hub off at the wall and on again | It comes back alone. Lights do not all go on |
| Close the laptop's lid for five minutes | The page still opens |

## Which devices work without a cloud

"Local" means: hub and device talk directly, and it works with the internet cable pulled.

| Device | Local? | What to know |
|---|---|---|
| **Air conditioner with an infrared remote** (nearly all in India) | **Yes**, with an infrared sender | One-way: the hub knows only what it sent. "Done" then means "sent", not "the AC obeyed". A thermometer or a metering plug is the only proof |
| Sender: Broadlink RM4 mini | [Yes, local](https://www.home-assistant.io/integrations/broadlink/) | Set it up with the maker's app once, and switch off its *lock* there, or Home Assistant is refused. It learns the buttons of your remote. ₹1,949 at Amazon on 28 December (from the project file; the page did not open for us on the 29th), imported ones cost [₹4,672](https://poshace.com/broadlink-rm4-mini-smart-remote-ir-blaster-hub-for-home-automation-with-alexa-google-assistant.html) |
| Sender: ESP32 with an infrared LED and ESPHome | Yes | Cheapest and fully yours, needs soldering |
| Codes: built in for [Daikin split units with an ARC43x or ARC466 remote](https://www.home-assistant.io/integrations/daikin_infrared/); [SmartIR](https://github.com/litinoveweedle/SmartIR) (MIT) has codes for Mitsubishi, Daikin, LG, Panasonic, Hitachi, Samsung, Haier, a few for Voltas; none found for Blue Star, Lloyd, Godrej, O General | Yes | Look for your exact remote before you buy the sender. If it is not there, learn five buttons: on 24, on 26, on 22, off, swing |
| **Tuya type**: most cheap bulbs, plugs and switches (sold as Smart Life, and under many Indian brands) | Not with the official integration: it [speaks only to the Tuya cloud](https://www.home-assistant.io/integrations/tuya/). With [Tuya Local](https://github.com/make-all/tuya-local) (MIT, an extra) **yes** | Each device needs a key, fetched once through the Smart Life login. Pairing it again changes the key. Many accept one connection only. Some stop answering when they cannot reach the cloud for long |
| **Philips WiZ** bulbs | [Yes, local](https://www.home-assistant.io/integrations/wiz/) | Check *Allow local* in the WiZ app. The easiest bulb. [₹549 for 9 W, B22 or E27, at Philips](https://in.shop.lighting.philips.com/products/philips-smart-wi-fi-pro-led-bulb), in stock |
| **TP-Link Tapo** plugs P100, P110 and bulbs L510 | [Yes, local](https://www.home-assistant.io/integrations/tplink/) | Asks for your Tapo login once. Whether it survives weeks without internet is not documented. P110 with a power meter, 16 A: [₹999 at Makerbazar](https://makerbazar.in/products/tapo-p110-16a-mini-smart-wi-fi-plug-with-energy-monitoring) in stock, ₹899 at [Reliance Digital](https://www.reliancedigital.in/collection/smart-plugs) in August |
| **Matter** devices | Yes, by design | Buy these when there is a choice. Check the logo on the box |
| **Zigbee** bulbs, relays, sensors | Yes | Needs a USB radio on the hub |
| **Atomberg fans** | Partly | The usual [extra integration](https://community.home-assistant.io/t/atomberg-fan-integration-for-home-assistant/718867) needs their cloud, except for its infrared way. The fan's own infrared remote works with the same sender as the AC |
| Alexa or Google plugs and "works with Alexa" only | No | Not usable for this home |

**A bulb needs its wall switch on.** If somebody switches it off at the wall, it is gone for the hub. A relay behind the switch solves that, but needs an electrician and usually a neutral wire.

**Heavy loads.** An AC can pull more than 10 A for hours. Never put it behind a 6 A or 10 A smart plug. Switching an AC off by cutting its power is bad for the compressor: use infrared, and the plug only as a meter.

## Buy, in this order
1. Nothing. The laptop, Tailscale and one device you own already.
2. One infrared sender, once you know that your remote is supported.
3. One WiZ bulb or Tapo plug.
4. After a month of daily use: the Green, or stay with the laptop.
