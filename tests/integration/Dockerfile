# D-Bus, Mosquitto and Victron's library. The Python here is newer than the 3.12 of Venus OS 3.8x, on which the unit tests run.
# docker build -t venus-grid-meter-test tests/integration
# docker run --rm -v "$PWD:/repo:ro" venus-grid-meter-test
FROM ubuntu:26.04@sha256:a8417def3fc37c2d8cf513fe69ef871d415a45a27847779fae461c5047710edd
RUN apt-get update && apt-get install -y --no-install-recommends \
    dbus mosquitto procps python3-dbus python3-gi python3-pip python3-pytest && rm -rf /var/lib/apt/lists/*
COPY requirements.txt /tmp/
RUN pip install --no-cache-dir --break-system-packages --require-hashes -r /tmp/requirements.txt
ARG VELIB_COMMIT=17bbcd4c632d3eda484cde611dc78bf8c2ba469f
ADD https://raw.githubusercontent.com/victronenergy/velib_python/${VELIB_COMMIT}/vedbus.py \
    https://raw.githubusercontent.com/victronenergy/velib_python/${VELIB_COMMIT}/ve_utils.py /velib/
RUN chmod -R a+rX /velib && useradd --create-home tester
USER tester
ENV PYTHONPATH=/repo/src:/repo/tests:/velib PYTHONDONTWRITEBYTECODE=1
WORKDIR /repo
# Every test gets its own bus, so all of them can run at the same time.
CMD ["sh", "-c", "python3 -m pytest -q --collect-only -p no:cacheprovider tests/integration | grep :: | \
     xargs -d '\\n' -P 8 -I{} dbus-run-session -- python3 -m pytest -q -p no:cacheprovider {}"]
