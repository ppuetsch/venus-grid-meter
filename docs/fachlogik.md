# Fachlogik: Was der Treiber entscheidet und warum

Stand: 2026-12-25. Die Herkunft jeder Zahl steht in der Spalte „Grundlage“:

- **gemessen**: an der Anlage ermittelt
- **Quellcode**: im Code von Tasmota oder Victron nachgelesen
- **übernommen**: Einstellung des abgelösten Treibers, nicht neu hergeleitet
- **gewählt**: vernünftiger Startwert ohne eigene Messung

## Aufbau

| Schicht | Module | Regel |
|---|---|---|
| Nachrichten | `messwerte`, `ehz`, `shelly` | Bytes werden geprüfte Messwerte oder ein Fehler, nichts dazwischen |
| Entscheidung | `messreihe`, `netzzaehler` | Keine Ein- und Ausgabe. Die Uhrzeit wird übergeben |
| Venus | `dbus_werte`, `venus` | `dbus_werte` übersetzt nur, `venus` spricht mit dem D-Bus |
| Ablauf | `ehz_quelle`, `ehz_empfang`, `ehz_abfrage`, `shelly_abfrage`, `__main__` | Ein Thread je Weg, entschieden und gemeldet wird nur im Hauptthread |

Die beiden Quellen teilen nur Netzwerk und GX-Gerät. Der Shelly wird direkt gefragt, nicht über den Broker und nicht über
Home Assistant.

## Der Fehler des abgelösten Treibers

Tasmota schickt zwei Arten von Nachrichten auf demselben Topic:

| Nachricht | Inhalt | Wann | Beweist |
|---|---|---|---|
| Einzelmeldung | nur `Power_curr` | sofort nach jedem gelesenen Telegramm, etwa jede Sekunde | Der Lesekopf sieht den Zähler |
| Sammelmeldung | alle Werte | alle 10 s | nur, dass Tasmota läuft |

Die Sammelmeldung enthält den **letzten** Wert, auch wenn der Lesekopf seit Stunden nichts mehr sieht. Die Prüfung auf
Gültigkeit ist in Tasmota auskommentiert (Quellcode, `xsns_53_sml.ino`, Version 13.4.0). Der abgelöste Treiber
unterschied beide nicht und kannte auch kein Höchstalter. Blieb der letzte Wert bei Bezug stehen, regelte ESS die
Batterie immer weiter ins Entladen, bei Einspeisung ins Laden.

Hier gilt: Leistung nur aus Einzelmeldungen, Zählerstände nur aus Sammelmeldungen, und auch die nur, solange
Einzelmeldungen kommen. Nach einem Neustart meldet Tasmota nämlich 0 kWh, bis der erste Wert gelesen ist. Vom Broker
aufbewahrte Nachrichten (retained) zählen nie, ihr Alter ist unbekannt.

## Zweiter Weg zum Lesekopf

Kommt über MQTT 2,5 s lang keine Einzelmeldung, fragt der Treiber Tasmota jede Sekunde direkt über die Web-API
(`Status 8`). Maßgeblich ist, ob Werte ankommen, nicht ob der Broker verbunden ist: Auch ein laufender Broker nützt
nichts, wenn Tasmota ihn nicht erreicht. Solange MQTT liefert, wird Tasmota nicht gefragt.

Auch die Web-API nennt immer den letzten Wert, ob frisch oder nicht. Deshalb zählt ein Wert nur, wenn sich Leistung oder
Zählerstand **seit der vorigen Abfrage geändert** haben. Nach einer Pause oder Störung fehlt der Vergleich, dann zählt
erst die zweite Abfrage.

Das genügt (gemessen): Von 577.000 Werten blieben 0,3 % drei Sekunden oder länger gleich und 0,03 % vier Sekunden oder
länger, höchstens sechs. In diesen Fällen springt kurz der Shelly ein. Fehlt auch er, verschwindet der Zähler im
seltensten Fall für einen Moment vom Bus. Die Messung umfasst nur Werte über 40 W. Bei kleinerer Leistung blieb der Wert
in einer Stichprobe von einer Minute nie länger als 2 s gleich.

## Welche Quelle gilt

| Regel | Wert | Grundlage |
|---|---|---|
| Eine Messung gilt als frisch | 2,5 s | gemessen: Einzelmeldungen kommen im Sekundentakt, größere Lücken sind selten |
| Der Lesekopf führt wieder | nach 10 s ohne Lücke | gewählt, damit ein wackelnder Lesekopf nicht ständig umschaltet |
| Der Zähler verlässt den Bus | 5 s ohne neue Meldung | gewählt, kurze WLAN-Aussetzer von 2 bis 4 s bleiben folgenlos |
| Abfrage des Shelly | jede Sekunde, höchstens 2 s Wartezeit | gemessen: Antwort meist nach 0,05 s, höchstens 0,3 s |
| Größte Leistung | 50 kW | gewählt, mehr als ein Hausanschluss mit 3 x 63 A |

- **Der Haushaltszähler führt**, weil er geeicht ist und weil nach ihm abgerechnet wird.
- **Fehlt der Shelly**, übernimmt der Lesekopf ohne Wartezeit. Eine wackelnde Quelle ist besser als keine.
- **Jede Messung der führenden Quelle wird genau einmal gemeldet.** Messungen der anderen werden nur gemerkt. Sonst
  bekäme die Regelung von Venus denselben Wert mehrfach.
- **Der Shelly ist genau genug:** Über zehn Stunden lagen die Stundenmittel 3 bis 7 W unter dem Haushaltszähler
  (gemessen am 25.12.2026). Bei schnellen Lastwechseln sind es kurz mehrere Hundert Watt, weil beide nicht im selben
  Moment messen.

## Phasenwerte

Der Haushaltszähler liefert nur die Summe. Leistung, Strom und Spannung je Phase kommen vom Shelly. Den Unterschied der
Summen tragen alle drei Phasen gleich, damit sie zusammen immer den Wert des Haushaltszählers ergeben.

Ohne Shelly wird die Leistung gedrittelt wie bisher. Strom und Spannung fehlen dann. Der abgelöste Treiber meldete
stattdessen immer 230 V, also einen erfundenen Wert.

## Zählerstände

Sie kommen nur vom Haushaltszähler. Der Shelly hat eigene, die nicht dazu passen: Er zählt jede Phase einzeln, der
Haushaltszähler saldiert. Führt der Shelly, bleiben die Stände stehen und springen danach auf den richtigen Wert. Nach
einem Neustart ohne Lesekopf fehlen sie.

## Beide Quellen fallen aus

Der Treiber meldet den Zähler vom Bus ab. So macht es auch Victrons eigener Treiber (Quellcode, `dbus-cgwacs`). In den
ESS-Einstellungen muss dafür ein Netzzähler als erforderlich eingestellt sein (`GridMeterRequired = 1`). Venus kennt für
den Fall den Alarm „Grid meter not found #49“.

Null zu melden wäre schlechter: ESS hielte das für ein ausgeglichenes Netz, und niemand bekäme den Ausfall mit.

## Absturz

Unerwartete Fehler beenden den ganzen Prozess, und der Dienstverwalter von Venus startet ihn neu. Hängt der Hauptthread,
beendet ihn der Kernel nach 10 s (`signal.alarm`, gewählt). In beiden Fällen verschwindet der Zähler vom Bus, statt mit
eingefrorenen Werten stehen zu bleiben.

## Welche Ausfälle getestet sind

| Ausfall | Test |
|---|---|
| Lesekopf verschoben, ohne Strom, liefert Unsinn | `tests/integration`, `tests/test_netzzaehler.py` |
| Broker beendet, fehlt beim Start oder für Tasmota nicht erreichbar | `tests/integration`, `tests/test_ehz_quelle.py` |
| Broker weg und Lesekopf verschoben, Broker und Shelly weg | `tests/integration`, `tests/test_ehz_abfrage.py` |
| Shelly weg, hängt, liefert Unsinn, fehlt beim Start | `tests/integration`, `tests/test_shelly_abfrage.py` |
| Beide Quellen weg und wieder da | `tests/integration` |
| Treiber beendet, D-Bus beendet oder angehalten, Hauptthread hängt | `tests/integration` |
| Beliebige Reihenfolge von Messungen und Lücken | `tests/test_netzzaehler.py` mit Hypothesis |
| Umschalten, Rückweg und selbsttätige Umkehr | `tests/integration/test_umschalten.py` |

`tests/integration` benutzt den echten Treiber, einen echten Mosquitto und einen eigenen D-Bus. Lesekopf und Shelly sind
nachgebaut. Nicht abgedeckt ist, wie Venus selbst reagiert.

## Noch offen

- **Tasmota ohne Broker:** Ob die vergeblichen Verbindungsversuche das Lesen des Zählers und die Web-API spürbar bremsen, ist
  am echten Gerät nicht geprüft. Lücken fängt der Shelly auf.
- **Verhalten von Venus beim Abmelden:** Dass der Alarm kommt und was die MultiPlus dann tun, ist an der Anlage noch
  nicht beobachtet.
- **Echte Phasenwerte:** Bisher sah ESS drei gleiche Phasen. Mit Phasenausgleich zählt die Summe, die Aufteilung der
  Sollwerte auf die MultiPlus sollte nach dem Umschalten trotzdem einmal geprüft werden.
- **Anhaltender Unterschied der Quellen** wird als `/Sources/Deviation` gemeldet, löst aber nichts aus. Bei nur zwei
  Quellen ist nicht entscheidbar, welche falsch liegt.
