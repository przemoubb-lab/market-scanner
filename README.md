# Market Scanner – Etap 1 (Free)

Działa bez serwera: GitHub Actions uruchamia `collector/run.py` 3x dziennie, zapisuje JSON do `docs/data/`, a GitHub Pages pokazuje `docs/index.html`.

## Uruchomienie (ok. 10 min)
1. Utwórz repozytorium na GitHubie i wgraj zawartość paczki.
2. Settings → Pages → Source: branch `main`, folder `/docs`.
3. Settings → Secrets → Actions → dodaj `SEC_USER_AGENT` = `Twoje Imie twoj@email.pl` (wymóg SEC).
4. Actions → scan → Run workflow. Po minucie odśwież stronę Pages.
5. Watchlistę, instrumenty i feedy zmieniasz w `config.json` (bez kodu).

Harmonogram jest w UTC (zimą 8:00 / 15:00 / 22:30 czasu PL; latem godzinę wcześniej) i GitHub może go opóźnić o kilka minut.

## Przetestowane
Logika scoringu, klastrowania, brak sygnałów ze źródeł C/D, brak zmyślonych dat, pomiar wyników po 1/3/7/30 dniach (5 testów offline, zielone).

## NIE przetestowane (brak sieci w moim środowisku)
Realne pobieranie: Stooq (symbole z config.json mogą wymagać poprawek, błędne pokażą się jako "niedostępne"), feedy RSS (adresy mogły się zmienić), SEC EDGAR, GitHub Pages. Pierwsze uruchomienie to test. Jeśli coś pokaże błąd, wklej mi go, poprawię.

## Ograniczenia tej wersji
- Sygnały to heurystyka słów kluczowych w nagłówkach, nie analiza AI; siła max 8/10.
- Ceny to dzienne zamknięcia z opóźnieniem, więc brak pomiaru 5/15/60 min i Unpriced Catalyst.
- Brak X, Truth Social i źródeł płatnych. Wpisy Trumpa tylko pośrednio przez media.
- Trafność kierunku nie odlicza ruchu rynku jako całości.
- Etap 2 (AI, Early Warning, korelacje, Earnings Radar) dopiero po potwierdzeniu, że Etap 1 działa.
