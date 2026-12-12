# Use a phone as the control surface

This is an optional second screen for the [development guest](../BUILD.md#phone-and-audio). Start with the built-in scenes. You can also [replay eleven changes](../site/taps.html) without a phone, network connection or QNX.

## Pair in the listening room

1. Use a private Wi-Fi network you trust. Keep volume low. On the Mac, open [Live.command](../Live.command). Wait for **QNX ready**, stop playback, choose a built-in 30-second scene and leave **Face forward** off.
2. Select **Use your phone** and read the network warning. **Show a QR code** starts a temporary HTTP listener on a private IPv4 address. Opening the dialog alone does nothing on the LAN.
3. Scan the code or enter the invitation address on the phone. Tap **Request controls**. Compare all four digits with the Mac. Allow only your own phone. If the numbers differ, cancel. Each request times out after a minute.
4. On the Mac, choose **Back to listening** and play the scene. Move the voice slider on the phone. Both screens should follow the same QNX setting. The scene plays on the Mac. Controls, meters and worker state cross this link. The Fit tab can generate its own optional tones on the phone.
5. Tap the phone countdown on the Mac and select **Disconnect phone**. The invitation lasts at most ten minutes from creation, including time spent waiting. Closing the Mac tab also ends the session. Restore any changed levels before leaving. Disconnecting only revokes access.

A dropped phone connection can rejoin during the same session using the same approved browser. To change phones, end the session and create another invitation. If the phone cannot reach the address, check that the devices can communicate on the same private network. Guest Wi-Fi often separates devices. Use the on-screen controls if in doubt.

## What this shares

The [invitation service](../bridge/pairing.py) binds the approved request to a browser cookie and permits one controller connection at a time. A copied invitation or controller URL alone cannot operate the guest. The link includes the same worker fault buttons as the [QNX panel](../phone/index.html). The network connection is **unencrypted**. The four digits help identify a request, without protecting against eavesdropping or an active network attacker. Never use public Wi-Fi or project a live QR code.

The Mac page stays on loopback. Its room server restricts playback to the built-in scenes while sharing. Disconnect before using personal recordings, microphone input or a scheduled word restart. Keep other launchers and relays closed. The guest has shared state and these restrictions apply to this room instance. The relay carries no audio stream, files or SSH session. The separate [acoustic delay test](LOOP.md) is a different workflow.

The older `make phone` command opens a [direct relay](../bridge/phone.py). Its URL grants control immediately and the relay lasts until Control-C. Treat the entire URL as private. The browser invitation is the better choice for a demonstration.

## Recheck locally

Run these from the repository root after [installing the test dependencies](../BUILD.md). Each pairing test substitutes a loopback address, so it never opens the controls on Wi-Fi.

```sh
world/.venv/bin/python tests/phone_link.py
world/.venv/bin/python tests/browser.py --only pair
world/.venv/bin/python tests/browser.py --guest --only pair
```

The [protocol checks](../tests/phone_link.py) cover expired, pending, approved, replayed and disconnected sessions. The [browser test](../tests/pair.cjs) uses separate Mac and phone browser contexts. On macOS [Core Image](../tests/scan_invite.m) reads the QR from the rendered page. Only the last command uses an idle QNX controller. It changes and restores a gain. These checks do not exercise a handset camera, a physical Wi-Fi link or a loudspeaker.
