DEVICE    ?= any
FIRMWARE  := firmware
MPREMOTE  := uv run mpremote
COMPOSE   := docker compose -f backend/docker-compose.yml
# Files copied to the device root (those that exist)
DFILES    := main.py bmp280.py settings.py

# Development shortcuts. Requires docker (server targets) and the uv-managed
# venv (device targets run mpremote through it).
#
#   make deploy    copy firmware code + .env to the Pico W
#   make run       execute current main.py on the device without deploying
#   make repl      open the interactive MicroPython REPL
#   make flash     install MicroPython firmware (one-time; board in BOOTSEL mode)
#   make up        start the backend (docker compose, detached)
#   make down      stop the backend
#   make logs      follow backend logs

.PHONY: help deploy run repl flash up down logs

help:
	@sed -n 's/^#   //p' Makefile

deploy:
	@for f in $(DFILES); do \
		[ -f $(FIRMWARE)/$$f ] && echo ">> copying $$f" \
			&& $(MPREMOTE) connect $(DEVICE) fs cp $(FIRMWARE)/$$f :$$f; \
	done; \
	@if [ -f .env ]; then \
		echo ">> copying .env"; \
		$(MPREMOTE) connect $(DEVICE) fs cp .env :.env; \
	else \
		echo "!! .env missing — create it: cp .env.example .env"; \
	fi

run:
	$(MPREMOTE) connect $(DEVICE) run $(FIRMWARE)/main.py

repl:
	$(MPREMOTE) connect $(DEVICE)

flash:
	@if [ ! -d /Volumes/RPI-RP2 ]; then \
		echo "!! Board not in BOOTSEL mode:"; \
		echo "   Unplug it, hold BOOTSEL and plug USB back in,"; \
		echo "   it should mount as /Volumes/RPI-RP2"; \
		exit 1; \
	fi
	@UF2=$$(ls -t RPI_PICO_W-*.uf2 2>/dev/null | head -1); \
	if [ -z "$$UF2" ]; then \
		echo "!! No RPI_PICO_W-*.uf2 found — download from:"; \
		echo "   https://micropython.org/download/RPI_PICO_W/"; \
		echo "   e.g. curl -LO https://micropython.org/download/RPI_PICO_W/RPI_PICO_W-latest.uf2"; \
		exit 1; \
	fi; \
	echo ">> copying $$UF2"; \
	cp $$UF2 /Volumes/RPI-RP2/ && diskutil eject /Volumes/RPI-RP2 && \
		echo ">> done — board reboots into MicroPython"

up:
	$(COMPOSE) up --build -d

down:
	$(COMPOSE) down

logs:
	$(COMPOSE) logs -f server
