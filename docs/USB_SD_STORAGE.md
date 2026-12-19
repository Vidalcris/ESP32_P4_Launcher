# USB SD Storage

Settings → USB SD → Start (Guition 4.3" and 7", v1.x and v3.x chips, M5Stack Tab5). Connect the PC
to the board's DevLink USB-C port (USB Serial/JTAG). The launcher closes the card and restarts once
into an isolated USB drive mode: only the display, touch, the SD card and the full-speed USB device
controller are used. The normal launcher, its file users, the network and the USB host do not start,
so nothing on the board can touch the card while the PC owns it.

Eject the drive in the PC's operating system: the PC sends SCSI START STOP UNIT (eject) and 3 s later
the board restarts into the normal launcher and mounts the card again. Holding the on-screen button
for two seconds is the fallback for hosts that do not send the eject command. Finish all transfers
and safely remove the drive in the host OS before using this fallback. The button fills as you hold
it and resets when you release or leave the touch target. A disconnect or suspend is not taken as
a safe eject.

- Full-speed USB: about 1 MB/s at best. Fine for configs, saves and ROMs; slow for gigabytes
  (the Wi-Fi file manager or a card reader is faster for those).
- Only cards the launcher can already mount (FAT32 or exFAT, 512-byte sectors). Nothing is formatted.
- The card runs at the bus width it starts with: the 4-bit -> 1-bit fallback of the normal launcher
  (components/fatfs/diskio_sdmmc.c) is not used here, so a card that times out shows as failed on
  the PC; restart normally and use the card there.
- Not offered on boards where it has not been tried: Elecrow (DevLink on a UART bridge), Waveshare
  3.5" / 7B. usb_storage_supported() in launcher/main/usb_storage.c is the list.
- USB IDs: Espressif's VID 0x303A with PID 0x82F1, next to HID device mode's 0x82F0 (lx_usbd). Neither
  is registered with Espressif's usb-pids list yet; a separate PID keeps Windows from reusing the HID
  mode's cached driver for the drive.

## Code

- launcher/main/usb_storage.c: the one-shot request (RTC memory + software reset), the isolated boot
  (app_main runs it right after bsp_init, before the C6 or any file user), the screen and the hold.
- components/lx_usbd/lx_msc.c: TinyUSB MSC callbacks on the raw card (sdmmc_read/write_sectors through
  a 4 KB DMA bounce buffer, partial sectors read-modify-written, writes synchronous, errors latched).
- components/fatfs/vfs/vfs_fat_sdmmc.c lx_fat_sdcard_detach_for_usb(): unmounts FatFS and the VFS path
  but keeps the card and the host (they belong to the USB boot until its restart).
- lx_devlink_prepare_storage_restart(): refuses while a PUT is open or an app runs, then answers every
  further command "restarting for USB storage".

## Validation

Host backend check (needs a host gcc):

    gcc -std=c11 -Wall -Wextra -Werror -Itests/host/msc_stubs -Icomponents/lx_usbd components/lx_usbd/lx_msc.c tests/host/msc_backend_test.c -o /tmp/p4_msc_test
    /tmp/p4_msc_test

This runs the callback code with mocked SDMMC and TinyUSB: unaligned and multi-sector reads/writes,
neighbouring bytes kept, DMA alignment, out-of-range rejection, eject and latched errors. It is not a
USB or hardware test.

The screen and hold loop also have a mocked host test: `python tests/host/usb_storage_ui_test.py`.
It checks hold duration, cancellation, host eject, unplug, and screen bounds.

Hardware checklist:
- Settings button and screen; the PC sees the drive with the right capacity.
- Eject on the PC: automatic return after 3 s. For a host that does not send eject, safely remove
  the drive and hold the on-screen button: progress fills over 2 s, and release or dragging outside
  immediately cancels it. A USB disconnect alone must not trigger return.
- Copy / edit / rename / delete small and large files, compare SHA-256 from the PC before and after,
  eject, hold, and check the launcher lists the apps and files.
- Cancel, no card, a DevLink transfer or an app running (refused), repeated cycles, unplug without
  writes. Removal during a write can damage the file system on the PC's side: use a spare card.
- After returning: DevLink, an app using HID device mode, USB keyboard / drive, Wi-Fi.
