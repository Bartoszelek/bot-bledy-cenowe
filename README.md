# Bot błędów cenowych

Co 10 minut (GitHub Actions) czyta nowe okazje z Pepper.pl, mydealz.de i hotukdeals.com, zostawia kandydatów na błąd cenowy (rabat ≥75% przy cenie wyjściowej ≥100 zł albo słowa typu „błąd cenowy”), pomija odzież damską i darmowe gry, oznacza elektronikę i smart home, i wysyła powiadomienie na Telegram.

Ustawienia: `config.json`. Sekrety (Settings › Secrets › Actions): `TELEGRAM_TOKEN` (wymagany), `TELEGRAM_CHAT_ID` (opcjonalny), `ANTHROPIC_API_KEY` (opcjonalny, dodatkowa ocena kandydatów).
