/* One host-side USB re-enumeration of the SIGMA fp (1003:c432), no cable action.
 * macOS libusb_reset_device on a fresh, non-claiming handle = USBDeviceReEnumerate:
 * port reset, then the host reads every descriptor again. The camera builds its
 * configuration descriptor on each GET_DESCRIPTOR (C0033158 -> C0032BE0 -> C00327B8),
 * so a dev USB-Shell's USBFIX already in RAM shows up as EP83 Bulk/1024.
 * Adapted from projects/isp-lab/archive/handoff-20261026/host/usb_reenumerate_once.c
 * (never run on the camera). Exactly one call; never retries. Caller stops fpshd first.
 * Build: cc -O2 -o usb_reenum usb_reenum.c -I/opt/homebrew/include/libusb-1.0 -L/opt/homebrew/lib -lusb-1.0
 */
#include <libusb.h>
#include <stdio.h>
#include <string.h>

int main(int argc, char **argv) {
    if (argc != 2 || strcmp(argv[1], "--once")) { fprintf(stderr, "usage: usb_reenum --once\n"); return 2; }
    libusb_context *ctx = NULL; libusb_device **list = NULL, *sel = NULL; libusb_device_handle *h = NULL;
    int rc = libusb_init(&ctx), found = 0;
    if (rc) return 3;
    ssize_t n = libusb_get_device_list(ctx, &list);
    if (n < 0) { libusb_exit(ctx); return 4; }
    for (ssize_t i = 0; i < n; i++) {
        struct libusb_device_descriptor d;
        if (!libusb_get_device_descriptor(list[i], &d) && d.idVendor == 0x1003 && d.idProduct == 0xc432) { sel = list[i]; found++; }
    }
    if (found != 1) { fprintf(stderr, "need exactly one SIGMA fp, found %d\n", found); rc = 5; goto out; }
    rc = libusb_open(sel, &h);
    if (rc) { fprintf(stderr, "open: %s\n", libusb_error_name(rc)); rc = 6; goto out; }
    puts("reenum=begin"); fflush(stdout);
    rc = libusb_reset_device(h);
    printf("reenum=returned rc=%d %s\n", rc, libusb_error_name(rc)); fflush(stdout);
    libusb_close(h);
    rc = (rc == 0 || rc == LIBUSB_ERROR_NOT_FOUND || rc == LIBUSB_ERROR_NO_DEVICE) ? 0 : 7;
out:
    libusb_free_device_list(list, 1); libusb_exit(ctx); return rc;
}
