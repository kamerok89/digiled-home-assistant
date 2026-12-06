# digiLed dla Home Assistant

![digiLed](custom_components/digiled/brand/logo.png)

Lokalna integracja kontrolerów digiLed przez External API. Bez MQTT i chmury.

## Instalacja z linku

1. W Katalogu społeczności / Marketplace wybierz **Dodaj z linku**.
2. Wklej `https://github.com/kamerok89/digiled-home-assistant`.
3. Dodaj repozytorium i wybierz **Pobierz / Zainstaluj**. Jeśli HA poprosi o połączenie z GitHubem, wykonaj wskazane kroki.
4. Gdy pojawi się prośba o restart, uruchom ponownie HA.
5. W **Ustawienia → Urządzenia i usługi → Dodaj integrację** wyszukaj **digiLed**.
6. Podaj adres IP kontrolera i token External API (jeśli wymagany).

W starszym HACS dodaj ten sam adres jako repozytorium własne typu Integracja.

## Konfiguracja kontrolera

Włącz External API w portalu digiLed. To token External API, nie hasło portalu.
Przy aktywnej białej liście dodaj IP Home Assistant. Każdy kontroler dodaje się osobno.
Zmianę adresu lub tokenu obsługuje menu Konfiguruj ponownie / Reconfigure.

## Funkcje

- Główne światło LED i osobne światła scen: włączanie, jasność, kolor HS.
- Temperatura bieli 2200–6500 K, gdy firmware ogłasza jej obsługę.
- Wybór efektów Start, Run i Stop dla każdej sceny. Nazwy efektów pochodzą ze słownika
  urządzenia i odpowiadają językowi ustawionemu w digiLed (polski/angielski).
  Zmiana języka jest wykrywana przy kolejnym odczycie, bez restartu HA.
  Brak tłumaczenia zachowuje techniczną nazwę efektu.
- Uruchamianie zapisanych schematów i dwa tryby zatrzymania, gdy API je obsługuje.
- Suwaki szybkości Start/Run/Stop (0–1000) dla każdej sceny i globalnie.
- Opóźnienia Start/Stop (0–60000 ms) dla scen i globalnie.
- Przełączniki koloru globalnego i szybkości globalnej dla każdej sceny.
- Konfiguracja sprzętowa: całkowita liczba LED, kolejność RGB i początek/liczba LED sceny.
- Diagnostyka: aktywne sceny, nazwa/faza/krok schematu, pozostały czas kroku,
  aktywność schematu i błąd wykonania.
- Stan odczytywany co 2 sekundy i w tle po poleceniach; nowe sceny dodawane automatycznie.
- Wersja firmware i odnośnik do portalu w informacjach urządzenia.

Światło główne pokazuje globalne parametry i włącza wszystkie sceny.
Sceny mogą mieć własne kolory. Ręczne polecenia przerywają aktywny schemat.
Przy równoległym MQTT Discovery pojawią się dodatkowe encje MQTT.

## Wymagania i status

Firmware musi udostępniać discovery z `product: digiLed` i stabilnym `device_id`,
endpointy scen oraz katalog efektów. Starsze discovery bez ID nie jest obsługiwane.
Integracja nie aktualizuje firmware ani nie edytuje kroków schematów.

Pierwsza wersja testowa. Klient HTTP przeszedł testy automatyczne; pełny test
na rzeczywistym Home Assistant i kontrolerze pozostaje do wykonania.
Repozytorium jest publiczne i można je instalować z linku; nie jest to wpis
w domyślnym katalogu Home Assistant.

## Suwaki i ustawienia

Po aktualizacji integracji uruchom ponownie HA. Na stronie kontrolera pojawią się
osobne encje, np. **Noc Szybkość Start**, **Noc Szybkość Run**, **Noc Szybkość Stop**.
Szybkość używa skali digiLed 0–1000, nie jednostki czasu ani procentów.
Przesunięcie suwaka ustawia lokalną szybkość danej sceny; pozostałe dwie szybkości
są pobierane z kontrolera i zachowywane. Włączenie przełącznika **Szybkość globalna**
przywraca dziedziczenie. Wyłączenie dziedziczenia zachowuje aktualne wartości.
Analogicznie działa **Kolor globalny**, także dla temperatury bieli.

Opóźnienia są wpisywane w milisekundach. Globalne opóźnienie ustawia je wszystkim
scenom; przy różnych opóźnieniach odczyt globalny odpowiada pierwszej scenie.
Zmiana parametrów korzysta z istniejącego zapisu konfiguracji w firmware i może
przerwać wykonywany schemat tak samo jak sterowanie w portalu.

Ustawienia liczby LED, kolejności kolorów i zakresów scen znajdują się w sekcji
**Konfiguracja**. Początek zakresu LED jest liczony od zera, zgodnie z External API.
Zakres musi mieścić się w całkowitej liczbie LED; nieprawidłową konfigurację odrzuca
kontroler, a HA pokazuje błąd polecenia. Zmiana liczby LED może zmienić zakresy scen
zgodnie z zachowaniem firmware. Te ustawienia są od razu stosowane w kontrolerze.

Edycja kroków schematów, konfiguracja Wi-Fi, MQTT, MiLight/TF-Bus/Modbus i aktualizacje
OTA pozostają w portalu digiLed; obecne External API nie udostępnia ich pełnej edycji.

## Testy

`python test/test-home-assistant.py` — klient na lokalnym serwerze HTTP (wymaga aiohttp).
`python test/test-controls.py` — zachowanie encji na minimalnych interfejsach HA.
Testy encji nie uruchamiają pełnego Home Assistant. Nowe funkcje należy sprawdzić
na kontrolerze po instalacji, w tym suwaki, dziedziczenie i ustawienia sprzętowe.

## Szybkie przełączanie

Stan przełączników świateł odpowiada `desiredOn` kontrolera, a nie samemu trwaniu
animacji. Po poleceniu wyłączenia przełącznik jest wyłączony także podczas efektu
Stop, dzięki czemu kolejne kliknięcie wysyła włączenie i może przerwać wygaszanie.
Stan jest aktualizowany po potwierdzeniu polecenia HTTP. Pełne odświeżenie odbywa
się w tle i nie blokuje następnej komendy; okresowy odczyt trwa co 2 sekundy.
Spóźniony odczyt rozpoczęty przed nowszą komendą nie nadpisuje jej potwierdzenia.

## Diagnostyka kontrolera

Od wersji 1.2.0 sekcja **Diagnostyka** zawiera dodatkowe sensory:

- czas pracy od uruchomienia (sekundy, klasa czasu trwania HA),
- temperaturę procesora, obciążenie CPU 0/1 i taktowanie,
- zajętą i wolną pamięć RAM i PSRAM oraz procent wykorzystania,
- zajęte i wolne miejsce plików portalu i konfiguracji oraz procent wykorzystania,
- rozmiar firmware i wolne miejsce na firmware.

Sensory pamięci mają jednostkę bajtów i klasę rozmiaru danych HA, co pozwala
wybrać w HA np. KiB lub MiB. Całkowita pojemność jest dostępna w atrybucie
`total_bytes`. Dane są odczytywane co 30 sekund przez osobny koordynator;
nie są częścią kolejki poleceń świateł.

Dane CPU, pamięci i uptime wymagają włączonej diagnostyki w digiLed. PSRAM
bez fizycznej pamięci i temperatura bez prawidłowego pomiaru są niedostępne.
Odmowa dostępu, wyłączona diagnostyka lub starszy firmware pozostawiają
odpowiednie sensory niedostępne; nie blokują działania świateł. Integracja
nie loguje się automatycznie hasłem portalu ani nie zmienia ustawień diagnostyki.
Nowe sensory wykorzystują istniejące `/api/diag/perf/live` i
`/api/diag/perf/storage`; ta zmiana nie wymaga aktualizacji firmware.

## Efekt Demo o identyfikatorze 256

W firmware do 2.0.0.151 katalog zawiera efekt **256: Demo – Ślepy Los**, ale walidator
HTTP odrzuca jego identyfikator. Naprawa jest w firmware **2.0.0.152**. Zaktualizuj
kontroler przez portal digiLed. Integracja 1.2.1 dodatkowo pokazuje kod HTTP i nazwę
błędnego parametru zwrócone przez urządzenie, zamiast ogólnego błędu połączenia.

## Efekt w standardowym oknie światła i wspólny panel

Od 1.3.0 światła poszczególnych scen udostępniają natywną funkcję **Efekt**.
Po kliknięciu światła HA może wyświetlić listę efektów Run obok podstawowych
kontrolek koloru i jasności. Lista i nazwy odpowiadają ustawieniom digiLed.
Zmiana efektu na włączonej scenie nie odtwarza ponownie animacji Start;
wybór efektu na wyłączonej scenie przez `light.turn_on` ustawia go i włącza scenę.
Światło główne LED nie udostępnia wyboru efektu, ponieważ sceny mogą mieć różne efekty.

Standardowy model światła HA nie ma parametru szybkości efektu. Szybkość pozostaje
encją `number`, a efekty Start/Stop i dodatkowy Run pozostają encjami `select`.
Żeby zebrać to w jednym miejscu, na edytowalnym pulpicie dodaj standardową kartę
**Encje**, a następnie wybierz encje po nazwach, np.:

- Święta (światło),
- Święta Run (wybór efektu),
- Święta Szybkość Run (suwak),
- opcjonalnie Święta Szybkość Start, Święta Szybkość Stop i efekty Start/Stop.

Nie potrzeba dodatkowych kart z katalogu. Kartę dodaje się do własnego pulpitu;
automatyczny widok Światła HA nie zbiera w jednej płytce encji `number` i `select`.
Instrukcja HA: https://www.home-assistant.io/dashboards/entities/
