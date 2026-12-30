Run against the production asynchronous observation writer:
```sh
dotnet run -c Release --project tests/ObservationHistoryRetention
```
The fixture stresses strict per-adapter retention, distinct measured recurrent and quiet exemplars, opaque singleton preservation through an 80-identity late flood, 128 newer foreign legacy records, full-fingerprint short-prefix collisions, global quota refusal, and callback progress/queue drops under a held cache lease. Explicit global cleanup preserves unrelated files. These checks concern storage/selection mechanics, not semantic classification, game compatibility or physical hardware.
