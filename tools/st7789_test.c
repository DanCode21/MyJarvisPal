#include <stdio.h>
#include <fcntl.h>
#include <unistd.h>
#include <sys/ioctl.h>
#include <linux/spi/spidev.h>
#include <linux/gpio.h>
#include <string.h>
#include <stdint.h>
#include <stdlib.h>
#include <errno.h>

#define WIDTH 240
#define HEIGHT 320
#define SPI_DEVICE "/dev/spidev0.0"
#define GPIO_DEVICE "/dev/gpiochip0"

static int spi_fd;
static struct gpiohandle_request dc_req, rst_req;

static void pabort(const char s)
{
perror(s);
abort();
}

static void spi_write(const uint8_t buf, size_t len)
{
struct spi_ioc_transfer tr = {
.tx_buf = (uintptr_t)buf,
.rx_buf = 0,
.len = len,
.speed_hz = 100000000,
.bits_per_word = 8,
};
if (ioctl(spi_fd, SPI_IOC_MESSAGE(1), &tr) < 0)
pabort("SPI transfer failed");
}

static void write_cmd(uint8_t cmd)
{
dc_req.values[0] = 0;
ioctl(dc_req.fd, GPIOHANDLE_SET_LINE_VALUES_IOCTL, &dc_req);
spi_write(&cmd, 1);
}

static void write_data(const uint8_t data, size_t len)
{
dc_req.values[0] = 1;
ioctl(dc_req.fd, GPIOHANDLE_SET_LINE_VALUES_IOCTL, &dc_req);
spi_write(data, len);
}

static void st7789_init(int bgr)
{
/ hardware reset /
rst_req.values[0] = 0;
ioctl(rst_req.fd, GPIOHANDLE_SET_LINE_VALUES_IOCTL, &rst_req);
usleep(20 1000);
rst_req.values[0] = 1;
ioctl(rst_req.fd, GPIOHANDLE_SET_LINE_VALUES_IOCTL, &rst_req);
usleep(150 1000);

write_cmd(0x36); // MADCTL
uint8_t madctl = bgr ? 0x00 : 0x08; // bit3=1 ↔ RGB, bit3=0 ↔ BGR
write_data(&madctl, 1);

const uint8_t cmds[] = {
0x3A, 1, 0x55, // 16-bit colour
0xB2, 5, 0x0C,0x0C,0x00,0x33,0x33,
0xB7, 1, 0x35,
0xBB, 1, 0x28,
0xC0, 1, 0x0C,
0xC2, 1, 0x01,
0xC3, 1, 0x0B,
0xC4, 1, 0x20,
0xC6, 1, 0x0F,
0xD0, 2, 0xA4,0xA1,
0xE0,14,0xD0,0x00,0x05,0x0E,0x15,0x0D,0x37,0x43,0x47,0x09,0x15,0x12,0x16,0x19,
0xE1,14,0xD0,0x00,0x05,0x0D,0x0C,0x06,0x2D,0x44,0x40,0x0E,0x1C,0x18,0
