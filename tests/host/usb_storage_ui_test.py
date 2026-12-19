"""Mocked screen/loop test: python tests/host/usb_storage_ui_test.py (host cc required)."""
from pathlib import Path
import tempfile, subprocess
source = (Path(__file__).resolve().parents[2] / "launcher/main/usb_storage.c").read_text()
# Compile the complete screen and loop with host stubs; mock time and touch.
source = "\n".join(l for l in source.splitlines() if not l.startswith("#include"))
stub = r'''
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <string.h>
#include <assert.h>
#include <setjmp.h>
#include <stdio.h>
#define RTC_NOINIT_ATTR
#define ESP_RST_SW 1
#define ESP_OK 0
#define LX_RGB(r,g,b) ((((r)&248)<<8)|(((g)&252)<<3)|((b)>>3))
#define pdMS_TO_TICKS(x) (x)
typedef int esp_err_t,sdmmc_card_t;
typedef struct { int display_w,display_h,display_rot; const char *id; } bsp_info_t;
typedef struct {int w,h;} lx_canvas_t;
typedef struct {int x,y;} bsp_touch_point_t;
static bsp_info_t board={800,480,0,"guition_p4_43_v3"};
static uint16_t screen;
static int scenario, frames, polls, stopped, full, partial, reset, auto_msg, safe_warning, disconnected, cancel_draw;
static int64_t now;
static jmp_buf done;
static const bsp_info_t *bsp_info(void){return &board;}
static int esp_reset_reason(void){return ESP_RST_SW;}
static void esp_restart(void){longjmp(done,1);}
static int bsp_display_init(void){return 0;}
static int lx_comp_init(void){return 0;}
static int bsp_touch_init(void){return 0;}
static int bsp_sdcard_mount(const char *p){(void)p;return 0;}
static int lx_fat_sdcard_detach_for_usb(const char *p,sdmmc_card_t **c){static int card;(void)p;*c=&card;return 0;}
static int lx_usbd_msc_start(sdmmc_card_t *c){assert(c);return 0;}
static void lx_usbd_msc_stop(void){stopped++;}
static void lx_usbd_msc_poll(void){polls++;assert(now<9000000);}
static bool lx_usbd_msc_connected(void){return scenario==0 || now<300000;}
static bool lx_usbd_msc_ejected(void){return scenario==1 && now>=500000;}
static int64_t esp_timer_get_time(void){return now;}
static void vTaskDelay(int ticks){(void)ticks;now+=10000;}
static void lx_comp_display_size(int *w,int *h){*w=board.display_w;*h=board.display_h;}
static int bsp_touch_read(bsp_touch_point_t *p,int n){
    (void)n;p->x=200;p->y=board.display_h-80;
    if(scenario==1)return 0;
    if(scenario==0){
        if(now>=100000&&now<900000)return 1;
        if(now>=1000000&&now<1700000){p->x=10;return 1;}
        return now>=1800000;
    }
    return now>=4000000;
}
static uint16_t *lx_comp_launcher_begin(void){frames++;return &screen;}
static void lx_comp_launcher_end(void){}
static void lx_canvas_init(lx_canvas_t *c,uint16_t *f,int w,int h,int rot){(void)f;(void)rot;c->w=w;c->h=h;}
static int lx_text_width(const char *s,int scale){return (int)strlen(s)*8*scale;}
static void lx_text(lx_canvas_t *c,int x,int y,const char *s,int color,int scale){
    (void)color;assert(x>=0&&x+lx_text_width(s,scale)<=c->w&&y>=0&&y+16*scale<=c->h);
    if(!strcmp(s,"PC ejected the card"))auto_msg++;
    if(!strcmp(s,"PC disconnected"))disconnected++;
    if(strstr(s,"safe removal"))safe_warning++;
    if(!strcmp(s,"Return to Launcher")&&partial&&now>=900000&&now<1800000)cancel_draw++;
}
static void lx_fill(lx_canvas_t *c,int x,int y,int w,int h,int color){
    assert(x>=0&&y>=0&&w>=0&&h>=0&&x+w<=c->w&&y+h<=c->h);
    if(color==LX_RGB(30,115,82)){if(w==c->w-200)full++;else partial++;}
}
'''
test=r'''
int main(void){
    int64_t since=0;
    assert(hold_progress(true,100,&since)==0);
    assert(hold_progress(true,1000100,&since)==500);
    assert(hold_progress(false,1000200,&since)==0 && !since);
    assert(hold_progress(true,3000000,&since)==0);
    assert(hold_progress(true,4999999,&since)==999);
    assert(hold_progress(true,5000000,&since)==1000);
    for(scenario=0;scenario<3;scenario++){
        now=10000;frames=polls=stopped=full=partial=reset=auto_msg=safe_warning=disconnected=cancel_draw=0;
        if(!setjmp(done))usb_storage_run();
        assert(stopped==1 && polls>100 && frames>4 && frames<polls);
        if(scenario==0)assert(now==3800000 && full==1 && partial>10 && cancel_draw>0 && safe_warning>0);
        if(scenario==1)assert(now==3500000 && auto_msg>0 && !full && !partial);
        if(scenario==2)assert(now==6000000 && disconnected>0 && full==1 && safe_warning>0);
    }
    puts("USB storage UI: hold, cancel, host eject, unplug, layout passed");
    return 0;
}
'''
with tempfile.TemporaryDirectory() as d:
    p=Path(d)/"test.c"; p.write_text(stub+source+test)
    x=Path(d)/"test"
    subprocess.run(["cc","-std=c11","-Wall","-Wextra","-Werror",str(p),"-o",str(x)],check=True)
    subprocess.run([str(x)],check=True)
