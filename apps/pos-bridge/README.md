# OneCore POS Hardware Bridge

This is a local companion service for OneCore POS. It runs on the cashier workstation and drives only explicitly configured printers/drawers. It is not a cloud service and must never listen on a public interface.

## Supported printer paths

- **USB on Windows:** connect the printer, install the manufacturer-supplied Windows driver, and configure its Windows print queue. Set `type: "windows"`, `queue` to the exact queue name, and `transport: "usb"`. The bridge submits RAW ESC/POS bytes through the Windows spooler; it does not replace the vendor USB driver or install an unsafe generic USB filter. Use a vendor driver/queue that supports RAW pass-through. Windows queue discovery: `python bridge.py --discover-windows`.
- **USB on Linux/macOS:** install the vendor driver and OS print queue; configure a CUPS queue (`type: "cups"`).
- **Ethernet receipt printer:** configure a fixed private LAN IP on TCP 9100. The bridge rejects public IPs and other ports.
- **Bluetooth SPP receipt printer:** pair the printer in the operating system, then configure its assigned COM port or Linux \`/dev/rfcomm*\` serial port. Install pyserial. The bridge does not support Bluetooth Low Energy (BLE) receipt printers where the vendor documents a writable GATT service and characteristic UUID. The UUIDs and chunk size must be configured for the exact printer model; proprietary BLE protocols are not universal.
- **Cash drawer:** connect to the configured receipt printer's drawer-kick port. The bridge sends the standard ESC/POS pulse only when the drawer mapping is explicitly configured.

## Install

1. Install Python 3.11 or later on the cashier workstation.
2. Install dependencies: \`python -m pip install -r requirements.txt\`.
3. Copy \`config.example.json\` to \`~/.config/onecore-pos-bridge/config.json\` (Windows: choose a protected per-user config directory).
4. Set \`api_base_url\`, organization ID, approved POS device ID and the one-time device token returned by OneCore device registration. The device must be approved by an organization administrator.
5. Generate a random \`bridge_key\` and store it only in the local config and the POS workstation's secure configuration. Never put it in a public web bundle.
6. Configure at least one printer profile. Example profiles are in \`config.example.json\`.
7. Run \`python bridge.py --check-config\`, then \`python bridge.py\`.
8. Verify \`http://127.0.0.1:17650/health\` from the OneCore app origin, print a test receipt, and verify command acknowledgements in the POS device monitor.

Protect the config file with OS user-only permissions (POSIX mode 0600). Do not share device tokens. Rotate/re-register a device after compromise.

## Durable command recovery

- The bridge keeps a local SQLite receipt journal at `~/.config/onecore-pos-bridge/commands.sqlite3` by default. Override with the non-secret `state_db` config path when the workstation image requires a different persistent directory.
- Keep this file on durable local storage with user-only permissions. It stores command IDs and terminal outcomes so a reclaimed command after a lost HTTP acknowledgement can resend the acknowledgement without repeating the physical print or drawer pulse.
- If the bridge restarts while a physical action was in progress, its outcome is ambiguous. The bridge fails the command as `uncertain` and does not automatically reprint or pulse the drawer. An operator must inspect the device before issuing a new command.
- Do not delete the receipt journal during normal upgrades or service restarts; removing it discards duplicate-action protection for previously delivered commands.

## Security boundaries

- HTTP listener binds only to \`127.0.0.1\`; never expose port 17650 to the LAN.
- Browser requests require an exact allowed Origin and \`X-OneCore-Bridge-Key\`.
- API polling uses the device-scoped token over HTTPS. The device API does not accept arbitrary printer paths, raw bytes, shell commands or destinations.
- Receipt content is text-only, bounded to 120 lines and 180 characters per line.
- Network printers must have a fixed private LAN IP and TCP 9100; queue/serial paths come from local administrator configuration, not the browser.
- Bridge does not store or process cardholder data. Payment terminals require their own provider-approved SDK/adapter and PCI assessment.

## Troubleshooting

- CUPS: confirm \`lpstat -p\` and test \`lp -d QUEUE -o raw\`.
- Windows USB: run `python bridge.py --discover-windows`; confirm the queue has a USB port and a RAW-capable vendor driver. Windows Bluetooth SPP: confirm a paired outgoing COM port appears. Ethernet: verify the reserved printer IP and TCP 9100 are reachable. Install pywin32 and pyserial from the pinned requirements.
- Bluetooth: pair using the OS first, then confirm the COM/rfcomm serial port exists. A Bluetooth pairing alone is not proof of print support.
- Network: check the printer has a reserved private LAN IP and raw printing is enabled on TCP 9100.
- Duplicate receipt: inspect command state before retrying; an acknowledgement timeout can occur after the printer physically printed.
- No command polling: ensure the API has the device-token-only poll/ack routes and the device is active and not revoked.

## Model certification

A model is supported only after a real test of pairing, restart/reconnect, receipt layout, Unicode, cut, paper-out, drawer pulse, timeout, network loss, duplicate acknowledgement and revocation on the declared OS/driver/firmware combination. Windows supports USB-connected printers through their installed Windows spooler queue, Bluetooth SPP through paired COM ports, Bluetooth LE through model-specific GATT settings, and Ethernet through private-LAN TCP 9100. USB direct-to-device access without a Windows printer queue is intentionally not supported. This repository does not claim universal Bluetooth, USB or printer model support.


## Install as a workstation service

- Linux: run bash install_linux.sh from this directory. On first run it creates a protected config file and exits; edit the file, then rerun the installer to enable the per-user systemd service with restart-on-failure.
- Windows 10/11: run PowerShell as the signed-in cashier user and execute install_windows.ps1. First run creates the config and exits; edit it, then rerun the installer to protect the config ACL and register a task at user logon. It does not install vendor printer drivers or pair Bluetooth devices; install/pair those using Windows first. Run `python bridge.py --discover-windows` to inspect installed queues and COM ports before configuring. BLE scanning is available with `python bridge.py --discover-ble`.

After editing the config, run python bridge.py --check-config --config PATH with the service virtual environment, restart the user service/task, and test the bridge health and a non-financial receipt.
