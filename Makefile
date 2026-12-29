PY = .venv/bin/python
MINUTES ?= 1
URL = http://127.0.0.1:8765
.PHONY: install start load stop dashboard verify demo test

install:
	python3 -m venv .venv
	.venv/bin/pip install -r requirements.lock

start:
	@mkdir -p .run
	@if kill -0 $$(cat .run/app.pid 2>/dev/null) 2>/dev/null; then echo "Server already running"; exit 1; fi
	@nohup $(PY) -m uvicorn app:app --host 127.0.0.1 --port 8765 --no-access-log > .run/app.log 2>&1 </dev/null & echo $$! > .run/app.pid
	@curl --retry 6 --retry-connrefused --retry-delay 1 -fs $(URL)/health && kill -0 $$(cat .run/app.pid)
	@echo "  $(URL)/"

load:
	@mkdir -p .run
	@if kill -0 $$(cat .run/load.pid 2>/dev/null) 2>/dev/null; then echo "Generator already running"; exit 1; fi
	@curl -fs $(URL)/health >/dev/null
	@nohup $(PY) load.py $(MINUTES) > .run/load.log 2>&1 </dev/null & echo $$! > .run/load.pid

stop:
	@for name in load app; do \
		if test -f .run/$$name.pid; then \
			pid=$$(cat .run/$$name.pid); \
			case "$$(ps -p $$pid -o args=)" in \
				*"load.py "*|*"uvicorn app:app "*) kill $$pid;; \
			esac; \
			rm -f .run/$$name.pid; \
		fi; \
	done

demo: start
	@trap '$(MAKE) stop' EXIT; trap 'exit 1' INT TERM; \
	$(MAKE) load || exit 1; \
	echo "Sending synthetic traffic for $(MINUTES) minutes. Press Ctrl+C to stop."; \
	pid=$$(cat .run/load.pid); \
	while kill -0 $$pid 2>/dev/null; do sleep 2; done

dashboard:
	$(PY) dashboard.py

verify:
	$(PY) verify.py

test:
	$(PY) -m unittest

.PHONY: incident
incident:
	$(PY) incident.py

.PHONY: fault recover burst
fault:
	mkdir -p .run
	touch .run/payment_fault

recover:
	rm -f .run/payment_fault

burst:
	$(PY) burst.py
