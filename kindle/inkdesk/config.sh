# InkDesk Kindle Thin Client Configuration (POSIX sh)
# Edit this to match your host Mac/Linux LAN IP(s) and port (space-separated)
SERVER_BASES="http://192.168.1.100:8787"

# Optional authentication tokens (leave empty unless enabled on server; never commit real tokens)
READ_TOKEN=""
CONTROL_TOKEN=""

# Fallback poll interval when manifest omits next_poll_seconds
FALLBACK_POLL_SECONDS=300

# Default RTC deep-sleep interval for battery mode (3600 = 60 min)
BATTERY_DEFAULT_SLEEP=3600

# Max seconds to wait for Wi-Fi connection per cycle
WIFI_TIMEOUT=25

# Max allowed frame size in bytes (2 MiB safety cap)
MAX_IMAGE_BYTES=2097152

# Plugged-in mode backup exit: rapid screen taps within 5s (0 to disable)
TOUCH_EXIT_TAPS=3
