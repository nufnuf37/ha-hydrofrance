# Shared polling — initial runtime primitive

Refs #20 #22 #27. SharedPolling is an independent asyncio component, not yet a Home Assistant DataUpdateCoordinator. It coalesces concurrent fetches for the same BSS ID, caches results for a bounded interval, limits cached station count, tracks a provider-wide Retry-After window, retains the last observation on typed transport errors with an explicit unavailable status, and cancels owned tasks on close. A successful empty response is distinguished from a network failure. A caller cancellation does not cancel other consumers.

A single shared instance must be owned and closed by the integration runtime. The current refresh interval is global for that instance; per-location settings, reference counting, cache eviction policy, provider-wide request concurrency, and HA coordinator setup/unload remain to be designed and tested. This component does not schedule background polling itself; HA must drive refresh. Retained observations must not be presented as fresh merely because they exist. A rate limit does not cancel requests that were already in flight.

`discard(key)` forgets one key (and cancels its in-flight fetch) without touching other keys or the provider-wide Retry-After window; VigiEau (#55) uses it when a profile's configuration changes, so a cached result is never served for the new configuration.

Tests use synthetic data, an injected monotonic clock and no network. Real aiohttp/HA integration remains pending. No issue closure or release.
