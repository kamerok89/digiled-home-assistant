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
- Stan odczytywany co 5 sekund i po poleceniach; nowe sceny dodawane automatycznie.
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
