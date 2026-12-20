# Meridian · Projekt 25

## Pierwsze uruchomienie

1. Rozpakuj ZIP przez „Wyodrębnij wszystkie”. Wejdź do folderu enterprise-ai-operating-system.
2. Kliknij dwukrotnie start_windows.bat. Potrzebny jest Python 3.12–3.14 z poleceniem py. Przy pierwszym uruchomieniu terminal pobierze biblioteki.
3. Zostaw okno terminala otwarte. Jeżeli przeglądarka nie otworzy się automatycznie, skopiuj z terminala adres http://127.0.0.1 wraz z portem.
4. Od razu zobaczysz podgląd fikcyjnej faktury Orion Design. Nie musisz uruchamiać pięciu poprzednich aplikacji.
5. Na koniec zatrzymaj program przez Ctrl+C w terminalu.

## Scenariusz 1 · Niedopłata

Otwórz kolejno zakładki po lewej.

- Dokument pokazuje fakturę FV-408 na 9 840 zł brutto.
- Powiązania pokazują płatność TX-103 na 8 000 zł. Brakuje 1 840 zł.
- Budżet wskazuje koszty działu Operacje o 10 000 zł powyżej planu. To osobna informacja, bez założenia, że ta faktura odpowiada za odchylenie.
- Procedury pokazują AP-02. Wyszukaj „Niedopłata”.
- Kliknij „Uruchom analizę”. W zakładce „Agenci i decyzja” sprawdź ustalenia, priorytet P2 i notatkę. Wpisz uzasadnienie i zdecyduj, czy ją zatwierdzić.
- Kliknij „Raport”, aby pobrać historię JSON. Po zatwierdzeniu dostępny jest też Excel z jednym wierszem faktury. Program nie zleca płatności.

## Scenariusz 2 · Wspólny rachunek i awaria

Kliknij „Nowa analiza”. Wybierz Lumen Studio, zaznacz symulację awarii i kliknij „Sprawdź dane”. Otwórz „Powiązania”. Na rachunek ACC-77 trafiły wpłaty dla dwóch firm. Kliknij „Uruchom analizę”. Po awarii odśwież stronę i wybierz „Ponów i kontynuuj”. Pojawi się priorytet P1, mimo że kwoty są zgodne.

## Scenariusz 3 · Nieprawidłowa faktura

Wybierz przykład z błędem kwoty brutto. Odczyt wykryje 100 zł różnicy. Nie powstanie sprawa, a po zamknięciu okna zobaczysz poprzednią analizę.

## Własne dane testowe

W „Nowa analiza” rozwiń „Własne dane testowe i wzory”. Pobierz wzory. Program zastępuje tylko wskazane pliki, więc niewybrane źródła nadal pochodzą z przykładu. Zachowaj układ faktury i nazwy pól. W grafie wpisuj kwoty w groszach. W Excelu wpisuj kwoty w złotych, bez formuł. Sprawdź nazwę działu i miesiąc faktury.

Ćwiczenie w VS Code. W pobranym grafie znajdź TX-103 i zmień cents z 800000 na 984000. Wybierz podstawowy przykład Orion i wczytaj zmieniony JSON. Uruchom analizę. Niedopłata powinna zniknąć, a priorytet zmienić się na P3.

## Opcje dodatkowe

Do odczytu skanu potrzebny jest Tesseract OCR z językiem eng lub pol. Szczegóły instalacji znajdziesz na https://tesseract-ocr.github.io/tessdoc/Installation.html.

Jeśli masz już Ollamę, sprawdź modele w PowerShell poleceniem ollama list. Gdy któregoś brakuje, pobierz go. Instalator jest na https://ollama.com/download/windows.

```powershell
ollama pull qwen2.5:3b
ollama pull embeddinggemma
```

Qwen tworzy i recenzuje notatkę po zaznaczeniu opcji AI przy nowej analizie. W zakładce „Procedury” można osobno włączyć lokalny RAG z obydwoma modelami. Weryfikuj każdą odpowiedź. Kiedy model zgłosi problem, możesz ponowić próbę lub rozpocząć analizę zapisanej sprawy od nowa w trybie reguł.

Dane zapisują się bez szyfrowania w %USERPROFILE%\.meridian25. Używaj tylko fikcyjnych materiałów. Ponowne uruchomienie aplikacji otwiera ostatnią zapisaną sprawę. Podglądy nie trafiają do historii spraw.

## Testy

Po pierwszym uruchomieniu otwórz folder w VS Code. W terminalu PowerShell wykonaj pierwsze polecenie. Drugie wymaga działającej Ollamy i obu modeli.

```powershell
.\.venv\Scripts\python.exe -m unittest -v
.\.venv\Scripts\python.exe -m tests.live
```
