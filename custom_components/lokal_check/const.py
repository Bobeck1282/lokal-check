"""Konstanten für Lokal-Check."""

from datetime import timedelta

DOMAIN = "lokal_check"
UNIFI_DOMAIN = "unifi"

CONF_FORCE_LOCAL = "force_local"
CONF_FORCE_CLOUD = "force_cloud"
CONF_IGNORED = "ignored"
CONF_NET_INCLUDE = "net_include"
CONF_NET_EXCLUDE = "net_exclude"

UPDATE_INTERVAL = timedelta(hours=1)
NETWORK_UPDATE_INTERVAL = timedelta(minutes=30)
