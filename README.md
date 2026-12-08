# Analiza konkurencji – ceny deweloperów (Swarzędz i okolice, Komorniki, Rokietnica)

Strona z cenami ofertowymi deweloperów, która sama aktualizuje się w każdy poniedziałek.
Pokazuje dla każdej inwestycji metraże, ceny, ceny za m², liczbę lokali w ofercie oraz **zmianę cen
w ciągu tygodnia i miesiąca** (liczoną na tych samych lokalach). Do tego standard wykończenia
z ręcznie uzupełnianego pliku Excel i raport XLSX w układzie arkusza „analiza konkurencji”.

**Jak to działa:** w każdy poniedziałek GitHub uruchamia skrypt (za darmo). Skrypt pobiera cenniki,
które deweloperzy muszą codziennie publikować na dane.gov.pl, porównuje je z cennikami sprzed 7 i 28 dni,
zapisuje wyniki i publikuje stronę pod stałym adresem `https://TWOJ-LOGIN.github.io/NAZWA-REPOZYTORIUM/`.
Z linku może korzystać każdy, bez logowania. Nic tu nie zależy od konta Claude.

---

## Konfiguracja krok po kroku (ok. 20 minut, jednorazowo)

### Krok 1. Załóż konto na GitHubie
1. Wejdź na https://github.com/signup i załóż darmowe konto (e-mail, hasło, login).
2. Potwierdź e-mail. Login będzie częścią adresu strony, np. `adam-kowalski` → `adam-kowalski.github.io`.

### Krok 2. Utwórz repozytorium
1. Po zalogowaniu kliknij **+** (prawy górny róg) → **New repository**.
2. **Repository name:** np. `ceny-deweloperow`.
3. Zaznacz **Public**. Darmowa strona (GitHub Pages) działa tylko z repozytorium publicznym.
   Kod i dane będą widoczne publicznie, ale i tak są to dane publiczne.
4. **Nie** zaznaczaj „Add a README file”, nie dodawaj .gitignore ani licencji.
5. Kliknij **Create repository**.

### Krok 3. Wgraj pliki
1. Rozpakuj ZIP `ceny-deweloperow.zip` na komputerze. W środku jest folder z plikami projektu.
2. **Włącz pokazywanie ukrytych plików.** Folder `.github` zaczyna się kropką, więc system go ukrywa:
   - **Mac (Finder):** naciśnij `Cmd + Shift + .` (kropka),
   - **Windows (Eksplorator):** Widok → Pokaż → **Ukryte elementy**.
3. Na stronie pustego repozytorium kliknij link **uploading an existing file**.
4. Otwórz rozpakowany folder, zaznacz **całą zawartość** (`.github`, `data`, `dane_reczne`, `scraper`,
   `site`, `config.yaml`, `requirements.txt`, `README.md`, `workflow-kopia.txt`) i przeciągnij do okna przeglądarki.
   Najlepiej użyć Chrome albo Edge, bo przeciąganie folderów działa tam bez problemu.
5. Poczekaj, aż wszystkie pliki się wczytają, a na dole kliknij **Commit changes**.
   GitHub może od razu sam uruchomić automat i pokazać czerwony ✗ (strona nie jest jeszcze włączona).
   To normalne: zignoruj go i przejdź dalej.
6. **Sprawdź**, czy w repozytorium widać folder `.github`. Jeśli **go nie ma**:
   - kliknij **Add file → Create new file**,
   - w polu nazwy wpisz dokładnie: `.github/workflows/aktualizacja.yml` (ukośniki same utworzą foldery),
   - otwórz w repozytorium plik `workflow-kopia.txt`, skopiuj całą treść i wklej w edytor,
   - kliknij **Commit changes**.

### Krok 4. Daj automatowi prawo zapisu
1. W repozytorium: **Settings** → (menu po lewej) **Actions** → **General**.
2. Na dole, w sekcji **Workflow permissions**, wybierz **Read and write permissions** → **Save**.

### Krok 5. Włącz stronę (GitHub Pages)
1. **Settings** → **Pages** (menu po lewej).
2. W **Build and deployment → Source** wybierz **GitHub Actions**. Nic więcej nie trzeba zapisywać.

### Krok 6. Pierwsze uruchomienie
1. Otwórz zakładkę **Actions** (u góry repozytorium).
   Jeśli GitHub pyta o włączenie workflow, kliknij zielony przycisk zgody.
2. Po lewej wybierz **Cotygodniowa aktualizacja cen** → po prawej **Run workflow** → **Run workflow**.
   Pola „Wyszukaj od nowa…” nie zaznaczaj, bo lista zbiorów jest już w paczce.
3. Odśwież stronę. Pojawi się przebieg z żółtą kropką. Po 5–15 minutach powinien mieć zielony ✓.
   Czerwony ✗ opisuje sekcja „Gdy coś nie działa”.

### Krok 7. Twój link
1. **Settings → Pages**. U góry zobaczysz „Your site is live at **https://…github.io/ceny-deweloperow/**”.
2. Ten link wysyłasz innym. Zakładki obszarów mają własne adresy, np. `…/ceny-deweloperow/#komorniki`.

Od teraz strona aktualizuje się sama w każdy poniedziałek rano.

---

## Codzienna obsługa

### Uzupełnianie standardu (działka, pokoje, okna, ogrzewanie…)
Tych informacji nie ma w żadnym rejestrze, więc są w pliku **`dane_reczne/standard.xlsx`**
(arkusz „Inwestycje”, jeden wiersz = jedna inwestycja). Dla Swarzędza plik jest już wypełniony danymi z arkusza z 25.11.2025 (34 inwestycje, z czego 16 połączonych
z cennikami z dane.gov.pl). Wiersze dla Komornik i Rokietnicy dopisujesz sam.

> **Uwaga: ten plik jest publiczny** (repozytorium jest publiczne), tak jak strona. Swoje wewnętrzne uwagi
> (np. „czekam na standard – mail wysłany”) wpisuj tylko w kolumnie **Notatka (niewidoczna na stronie)**.
> Ta kolumna nie trafia na stronę ani do raportu, ale nadal jest widoczna w samym pliku w repozytorium.

1. W repozytorium otwórz `dane_reczne/standard.xlsx` → przycisk **Download** (ikona pobierania).
2. Edytuj w Excelu. **Nie zmieniaj** nazw kolumn ani kolumny **Klucz**.
3. W repozytorium wejdź do folderu `dane_reczne` → **Add file → Upload files** → przeciągnij plik o tej samej nazwie → **Commit changes**.
4. Workflow uruchomi się sam i po kilku minutach strona pokaże nowe dane.

**Skąd wziąć klucz nowej inwestycji?** Na stronie kliknij inwestycję. Jeśli nie ma opisu standardu,
zobaczysz jej klucz do skopiowania. Klucze są też w ostatnim wierszu raportu XLSX.
Inwestycję, której nie ma na dane.gov.pl (np. sprzedawaną z rynku wtórnego), dodaj z pustym kluczem.
Wpisz wtedy w kolumnie **Obszar** id obszaru (`swarzedz`, `komorniki` albo `rokietnica`).

### Zmiana obszarów albo dodanie miejscowości
1. Otwórz `config.yaml` → ikona ołówka (Edit) → dopisz miejscowość albo gminę → **Commit changes**.
2. **Actions → Cotygodniowa aktualizacja cen → Run workflow → zaznacz „Wyszukaj od nowa”** → Run.
   Wyszukiwanie trwa ok. 15–25 minut. Bez ręcznego uruchomienia lista zbiorów i tak odświeża się co 4 tygodnie.

### Zmiana dnia lub godziny aktualizacji
W pliku `.github/workflows/aktualizacja.yml` zmień linię `- cron: "15 5 * * 1"`
(minuta, godzina **UTC**, dzień miesiąca, miesiąc, dzień tygodnia; 1 = poniedziałek).

---

## Gdy coś nie działa
- **Czerwony ✗ w Actions:** kliknij przebieg, potem krok z ✗, i przeczytaj ostatnie linie logu.
  - Błąd w kroku **publikuj** (`Pages … not enabled`): wróć do Kroku 5 (Source = GitHub Actions).
  - Błąd przy **Zapis danych** (`permission denied` / `403`): wróć do Kroku 4.
  - Błąd przy **Pobranie cen** (np. timeout): dane.gov.pl bywa chwilowo niedostępne. Kliknij **Re-run jobs**.
- **Strona pokazuje „Nie udało się wczytać danych”:** pierwszy przebieg jeszcze się nie skończył albo się nie udał.
- **GitHub wysłał e-mail, że wyłączył zaplanowany workflow** (bo w repozytorium przez 60 dni nic się nie działo):
  wejdź w Actions i kliknij **Enable workflow**. Cotygodniowe zapisy danych zwykle temu zapobiegają.
- **Brakuje jakiejś inwestycji:** deweloper może nie publikować cennika na dane.gov.pl albo jego miejscowości
  nie ma w `config.yaml`. Dopisz ją i uruchom wyszukiwanie od nowa.

## Co jest w danych (i czego nie ma)
- Ceny **ofertowe**, nie transakcyjne. Lokale oznaczone jako sprzedane lub zarezerwowane są pomijane, jeśli plik dewelopera podaje status.
- **Zmiana tydz./mies.** to średnia zmiana ceny za m² **tych samych lokali** względem cenników sprzed 7 i 28 dni.
- Niektórzy deweloperzy nie podają numerów lokali („bez nr”) albo zmienili numerację przy nowej strukturze plików
  (od 11.11.2026, np. `B2.C.1.1` → `NF_SV-B2.C.1.1`). Wtedy lokale są dopasowywane po końcówce numeru, a w ostateczności
  po typie i metrażu (identyczne lokale w kolejności ceny). Takie porównanie jest przybliżone.
- Nazwy inwestycji i ulic pochodzą z plików deweloperów i bywają niechlujne. Ładną nazwę ustawisz w `standard.xlsx`
  (kolumna **Inwestycja**), podając klucz inwestycji.
- Typ mieszkanie/dom jest taki, jak podaje deweloper.
- Liczba pokoi pojawia się automatycznie tylko wtedy, gdy deweloper ją publikuje. W pozostałych przypadkach pochodzi z `standard.xlsx`.

## Pliki
| Ścieżka | Co to jest |
|---|---|
| `config.yaml` | obszary (gminy i miejscowości), przedziały metrażu, ustawienia wyszukiwania |
| `dane_reczne/standard.xlsx` | dane ręczne: status, działka, liczba pokoi, standard wykończenia |
| `scraper/zbierz.py` | cotygodniowy pomiar: ceny teraz / tydzień temu / miesiąc temu, raporty |
| `scraper/wyszukaj_zbiory.py` | wyszukiwanie zbiorów deweloperów z lokalami w obszarach |
| `scraper/wspolne.py` | czytanie plików cenowych (CSV, XLSX, XML, JSON) |
| `scraper/raport_xlsx.py` | raport XLSX w układzie arkusza analizy konkurencji |
| `site/` | strona (HTML, CSS, JavaScript) |
| `data/` | wyniki (aktualizowane automatycznie): `latest.json`, `trend.json`, `zbiory.json`, `raporty/*.xlsx` |
| `.github/workflows/aktualizacja.yml` | harmonogram i kroki automatu |
| `workflow-kopia.txt` | kopia pliku workflow do Kroku 3 |

Koszt: 0 zł. Publiczne repozytoria mają darmowe minuty GitHub Actions i darmowe GitHub Pages.
