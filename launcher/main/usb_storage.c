/* One-shot isolated boot. No App Manager, DevLink, C6 networking, Store,
 * file manager, USB host, or home tasks can touch /sd while USB owns it. */
#include "usb_storage.h"
#include "bsp.h"
#include "lx_comp.h"
#include "lx_gfx.h"
#include "lx_usbd.h"
#include "esp_attr.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "esp_vfs_fat.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include <string.h>

#define STORAGE_MAGIC 0x53444D53u
#define HOLD_US       2000000LL
#define EJECT_US      3000000LL
#define DRAW_IDLE_US   500000LL
#define DRAW_HELD_US    50000LL
static RTC_NOINIT_ATTR uint32_t s_request;

/* Boards whose DevLink USB-C port (USB-Serial-JTAG on PHY 0, as for HIDD) was tried as a USB drive.
 * Others (Elecrow: DevLink on a UART bridge; Waveshare 3.5" / 7B: not tried) stay out until tried. */
bool usb_storage_supported(void)
{
    static const char *const ok[] = { "guition_p4_43", "guition_p4_43_v3", "guition_p4_7", "guition_p4_7_v3",
                                      "m5stack_tab5" };
    const char *id = bsp_info()->id;
    for (size_t i = 0; i < sizeof(ok) / sizeof(ok[0]); i++)
        if (!strcmp(id, ok[i])) return true;
    return false;
}

bool usb_storage_requested(void)
{
    bool requested = s_request == STORAGE_MAGIC && esp_reset_reason() == ESP_RST_SW;
    s_request = 0; /* one shot, including failure/panic */
    return requested && usb_storage_supported();
}

void usb_storage_request_restart(void)
{
    s_request = STORAGE_MAGIC;
    esp_restart();
}

static void center(lx_canvas_t *c, int y, const char *text, uint16_t color, int scale)
{
    lx_text(c, (c->w - lx_text_width(text, scale)) / 2, y, text, color, scale);
}

/* Progress comes from the same clock that controls the actual long press.
 * Leaving the touch target cancels the hold, even if the finger is still down. */
static int hold_progress(bool held, int64_t now, int64_t *since)
{
    if (!held) { *since = 0; return 0; }
    if (!*since) *since = now;
    int64_t elapsed = now - *since;
    return elapsed >= HOLD_US ? 1000 : (int)(elapsed * 1000 / HOLD_US);
}

static void draw(const char *state, const char *detail, bool safe,
                 bool controls, bool auto_return, int progress)
{
    const bsp_info_t *b = bsp_info();
    uint16_t *fb = lx_comp_launcher_begin();
    if (!fb) return;
    lx_canvas_t c;
    lx_canvas_init(&c, fb, b->display_w, b->display_h, b->display_rot);
    lx_fill(&c, 0, 0, c.w, c.h, LX_RGB(16, 25, 43));
    center(&c, 48, "USB SD STORAGE", LX_RGB(224, 240, 255), 3);
    center(&c, 128, state, safe ? LX_RGB(102, 220, 159) : LX_RGB(105, 181, 255), 2);
    center(&c, 184, detail, LX_RGB(220, 230, 243), 2);
    center(&c, 235, "Do not remove the SD card.", LX_RGB(220, 230, 243), 2);
    if (controls && !auto_return) {
        center(&c, 265, "Eject on PC for automatic return.", LX_RGB(220, 230, 243), 2);
        if (!safe)
            center(&c, 295, "If needed, hold only after safe removal.", LX_RGB(255, 215, 145), 2);
        int x = 100, y = c.h - 115, width = c.w - 200;
        lx_fill(&c, x, y, width, 80, LX_RGB(38, 84, 150));
        if (progress)
            lx_fill(&c, x, y, width * progress / 1000, 80, LX_RGB(30, 115, 82));
        center(&c, y + 15, progress == 1000 ? "Returning to Launcher..." :
               progress ? "Keep holding..." : "Return to Launcher", LX_RGB(255, 255, 255), 2);
        center(&c, y + 51, "Hold for 2 seconds", LX_RGB(215, 230, 250), 1);
    }
    lx_comp_launcher_end();
}

void usb_storage_run(void)
{
    /* Display and touch may be used, but no normal startup services. */
    if (bsp_display_init() != ESP_OK || lx_comp_init() != ESP_OK || bsp_touch_init() != ESP_OK)
        esp_restart();
    draw("Preparing card...", "Starting isolated USB mode", false, false, false, 0);
    sdmmc_card_t *card = NULL;
    esp_err_t err = bsp_sdcard_mount("/sd");
    if (err == ESP_OK) err = lx_fat_sdcard_detach_for_usb("/sd", &card);
    if (err == ESP_OK) err = lx_usbd_msc_start(card);
    if (err != ESP_OK) {
        draw("Unable to start USB storage", "Returning to normal Launcher...", true, false, false, 0);
        vTaskDelay(pdMS_TO_TICKS(3500));
        esp_restart();
    }
    bool seen_host = false, last_connected = false, last_ejected = false;
    int64_t held_since = 0, next_draw = 0, ejected_at = 0;
    int last_progress = -1;
    for (;;) {
        lx_usbd_msc_poll();
        bool connected = lx_usbd_msc_connected();
        if (connected) seen_host = true;
        bool ejected = lx_usbd_msc_ejected();
        int64_t now = esp_timer_get_time();
        /* The host's explicit eject still returns automatically after 3 s.
         * USB reset, suspend or detach do not count as a safe eject. */
        if (ejected && !ejected_at) ejected_at = now;
        if (ejected_at && now - ejected_at >= EJECT_US) break;

        /* Manual fallback: the user confirms that the drive is safely removed.
         * Poll touch before drawing, so the progress resets on release. */
        bsp_touch_point_t pt;
        int w, h;
        lx_comp_display_size(&w, &h);
        bool held = !ejected_at && bsp_touch_read(&pt, 1) > 0 &&
                    pt.x >= 100 && pt.x < w - 100 &&
                    pt.y >= h - 115 && pt.y < h - 35;
        int progress = hold_progress(held, now, &held_since);
        /* Idle draws stay infrequent, keeping the USB polling loop responsive.
         * Redraw at 20 Hz only during a hold; release and eject redraw promptly. */
        if (now >= next_draw || connected != last_connected || ejected != last_ejected ||
            (progress == 0 && last_progress > 0) || (progress > 0 && last_progress <= 0) ||
            progress == 1000) {
            draw(ejected_at ? "PC ejected the card" : connected ? "Connected to PC" :
                 seen_host ? "PC disconnected" : "Waiting for PC",
                 ejected_at ? "Returning to the launcher..." : connected ? "Use your PC file manager." :
                 seen_host ? "Return only after safe removal." : "Connect the DevLink USB port.",
                 ejected_at || !seen_host, true, ejected_at != 0, progress);
            last_connected = connected;
            last_ejected = ejected;
            last_progress = progress;
            next_draw = now + (held ? DRAW_HELD_US : DRAW_IDLE_US);
        }
        if (progress == 1000) break;
        vTaskDelay(1);
    }
    /* No command callbacks can race this: the polling loop has stopped and
     * all SD writes complete synchronously. A fresh boot mounts FAT anew. */
    lx_usbd_msc_stop();
    esp_restart();
}
