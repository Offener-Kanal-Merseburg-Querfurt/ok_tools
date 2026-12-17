Dieses Kapitel ist für Administratorinnen und Administratoren. Es erklärt alle
Einstellungen, die OK-Tools im Browser anbietet: wo sie stehen, was jedes Feld
bewirkt und welche Werte sich bewährt haben. Was nur der Server-Betreuer in der
Datei `.env` einstellen kann, steht am Ende.

[TOC]

## 1. Wo die Einstellungen sind {#ueberblick}

Menü: *Einstellungen & Stammdaten → Konfiguration*. Die Seite zeigt eine Kachel
pro Einstellungsformular; ein Klick öffnet das Formular direkt.

![Die Seite „Konfiguration“ mit einer Kachel pro Formular](bilder/e01-konfiguration.jpg "Konfiguration: jede Kachel öffnet ein Formular.")

- **Nur aktive Module erscheinen.** Ist ein Modul auf diesem Server
  ausgeschaltet (zum Beispiel Ausleihe oder Austausch), fehlen seine Kachel und
  sein Abschnitt in diesem Kapitel gilt hier nicht.
- **Wer sie sieht.** Superuser sehen alle Formulare. Andere Mitarbeitende sehen
  nur Formulare, für die ihnen die Rechte „anzeigen“ oder „ändern“ gegeben
  wurden. Die Benachrichtigungseinstellungen sind nur für Superuser.
- **Jedes Formular gibt es einmal.** Es gibt keine Liste und kein „Hinzufügen“:
  Man ändert immer dieselben Einstellungen und speichert unten rechts mit
  **Speichern** oder **Sichern und weiter bearbeiten**. Über **Geschichte**
  oben rechts sieht man, wer wann etwas geändert hat.
- Unten in der Seitenleiste steht die installierte Version, z. B.
  „OK-Tools 4.73.0 · d0594f9“. Sie hilft bei Rückfragen an den Support.

## 2. Was für alle Formulare gilt {#grundsaetze}

**Pflichtfelder** sind mit einem roten Stern markiert. Fehlt etwas, bleibt das
Formular offen und das Feld wird rot markiert.

**Passwörter, API-Schlüssel und Zugriffstoken** werden nie wieder angezeigt.
Das Feld bleibt leer, darunter steht „Ein Wert ist gespeichert“.

- Feld leer lassen und speichern: Der gespeicherte Wert bleibt.
- Neuen Wert eintragen und speichern: Er ersetzt den alten.

**Pfade** wie `/mnt/nas/Mediathek` sind Pfade auf dem Server, so wie OK-Tools
sie sieht, nicht Laufwerksbuchstaben am eigenen PC. Welche Ordner es gibt, weiß
der Server-Betreuer.

**Speicherort oder Pfad.** Viele Formulare bieten beides: eine Auswahl unter den
*Speicherorten* (Menü *Archiv & Medien → Speicherorte*) und darunter ein
Pfadfeld. Ist ein Speicherort gewählt, gilt er, und das Pfadfeld wird nur als
Ersatz benutzt. Speicherorte sind besser: Ihr Zustand wird überwacht, und eine
Änderung am Speicherort wirkt überall.

**Zeitpläne.** Wann etwas automatisch läuft (Scans, Synchronisierung, Backups),
steht nicht in diesen Formularen, sondern unter *System → Periodische
Aufgaben* (siehe [Abschnitt 13](#system)).

!!! hinweis ""
    Eine Einstellung wirkt ab dem Speichern. Läuft gerade eine Aufgabe (ein
    Export, ein Scan), arbeitet sie mit den alten Werten zu Ende.

## 3. Organisation und Registrierung {#organisation}

### Organisationskonfiguration {#organisation-daten}

Name, Logos und Kontaktdaten des Kanals. Sie erscheinen in der Seitenleiste,
auf Formularen, in E-Mails und in den Austausch-Metadaten.

![Organisationskonfiguration mit Name, Kurzname, Beschreibung und Logos](bilder/e02-organisation.jpg "Organisationskonfiguration: Grundinformationen.")

| Bereich | Felder | Wirkung |
|---|---|---|
| Grundinformationen | Organisationsname, Kurzname, Beschreibung | Voller Name auf Formularen und in E-Mails; Kurzname dort, wo wenig Platz ist; die Beschreibung ist ein Begrüßungstext. |
| | Großes Logo, Kleines Logo | Großes Logo für die ausgeklappte Seitenleiste, kleines (quadratisch oder SVG) für die eingeklappte. Hochladen mit dem Pfeil rechts, „Löschen“ entfernt das Logo. |
| Kontaktinformationen | Webseite, E-Mail, Telefon, Fax, Adresse, Öffnungszeiten | Erscheinen auf Formularen und in E-Mails an Nutzende. Adresse und Öffnungszeiten sind mehrzeilig. |
| Regulierung & Trägerschaft | Landesmedienanstalt, Träger, Bundesland | Kürzel der Landesmedienanstalt (z. B. MSA) und des Trägers; das Bundesland wird in die Austausch-Metadaten geschrieben. |
| Sendeplan | Sendestart, Sendeende | Standard-Sendezeit eines Tages in der Planung. |
| Integration | PeerTube-Kanal | Kennung des eigenen PeerTube-Kanals. |
| Rechtstexte | Datenschutzerklärung, Impressum, AGB | Optional. Eine eigene Datenschutzerklärung ersetzt den Standardtext auf der Datenschutzseite der Registrierung. Impressum und AGB werden gespeichert, aber derzeit auf keiner Seite angezeigt. |

### Registrierungskonfiguration {#registrierung}

| Feld | Wirkung |
|---|---|
| Registrierungsformular-Typ | Ob das Anmeldeformular als PDF, HTML oder Text erzeugt wird. |
| Registrierungsformular-PDF | Dateiname der PDF-Vorlage im Ordner `files/` auf dem Server. Eine neue Vorlage legt der Server-Betreuer dort ab. |

## 4. Ausleihe {#ausleihe}

Menü-Kachel *Ausleih-Konfiguration*. Gilt für Ausleihe, Rückgabe, Erinnerungen
und den Etikettendrucker.

### Genehmigung {#ausleihe-genehmigung}

| Feld | Wirkung |
|---|---|
| Nutzeranfrage erfordert Genehmigung | An: Anfragen, die Nutzende selbst stellen, müssen per E-Mail-Link genehmigt werden, bevor sie gelten. |
| Basis-URL der Website | Adresse, mit der die Links in den Genehmigungs-E-Mails beginnen, z. B. `https://portal.okmq.de`. Muss die echte Adresse des Servers sein, sonst führen die Links ins Leere. |
| URL-Vorlage für Ausleihanfragen | Link zur Anfrage für Nutzende; `{rental_id}` wird durch die Nummer ersetzt. |
| E-Mail-Adressen für Genehmigungsbenachrichtigungen | Wer die Genehmigungs-Mails bekommt, durch Komma getrennt. Leer: alle Mitarbeitenden. |
| Maximales Alter des Genehmigungs-Tokens | Wie lange ein Genehmigen- oder Ablehnen-Link gilt, in Sekunden. 604800 = 7 Tage. |

### Erinnerungen, Fotos, Scannen {#ausleihe-erinnerungen}

| Feld | Wirkung |
|---|---|
| Automatische Rückgabe-Erinnerungen | An: Nutzende bekommen vor dem Rückgabetermin eine E-Mail. |
| Erinnerungsstunden vor Rückgabe | Wie viele Stunden vorher, Standard 24. |
| Erinnerung an fehlendes Material (Tage) | Fehlt nach der Rückgabe Verbrauchsmaterial, wird die Person alle so viele Tage erinnert. 0 = nie. |
| Artikelfotos anzeigen, Raumfotos anzeigen | Fotos in der Ausleihe und auf dem Dashboard. Die Inventarfotos selbst kommen aus den Inventar-Foto-Einstellungen ([Abschnitt 5](#inventar)). |
| Signalton beim Scannen | Kurzer Ton bei gelungenem oder fehlgeschlagenem Scan. Standardmäßig aus, weil es am Tresen sonst laut wird. |

### Etikettendrucker {#ausleihe-drucker}

Ein Netzwerk-Etikettendrucker mit TSPL (z. B. TSC TE210). Ist eine Adresse
eingetragen, schickt OK-Tools Rollenetiketten direkt an ihn. Leer: Etiketten
werden nur über den Browser gedruckt.

![Abschnitt Etikettendrucker der Ausleih-Konfiguration](bilder/e03-ausleihe-etikettendrucker.jpg "Etikettendrucker: Adresse, Auflösung, Abstand, Schwärzung und Versatz.")

| Feld | Wirkung |
|---|---|
| Etikettendrucker-Adresse, -Port | IP-Adresse oder Name des Druckers im Netz; Port meist 9100. |
| Auflösung | 203 oder 300 dpi, steht auf dem Typenschild des Druckers. |
| Etikettenabstand (mm) | Abstand zwischen zwei Etiketten auf der Rolle. **Nachmessen:** Ein falscher Wert lässt den Drucker über das nächste Etikett hinausfahren. |
| Schwärzung | 0 bis 15. Höher, wenn die Balken grau bleiben; niedriger, wenn sie verlaufen. |
| Druckgeschwindigkeit | Zoll pro Sekunde; langsamer druckt sauberer. |
| Horizontaler / Oberer Versatz (mm) | Verschiebt den Druck nach rechts bzw. nach unten, wenn er nicht mittig sitzt. |

Die Etikettengrößen selbst stehen unter *Etikettenformate*
([Abschnitt 12](#stammdaten)).

### Arbeitszeiten und Organisationszugriff {#ausleihe-zeiten}

**Arbeitszeiten:** Öffnungs- und Schließzeit pro Wochentag. Abholung und
Rückgabe einer Ausleihe müssen in diese Zeiten fallen. Beide Felder eines Tages leer lassen, wenn
an diesem Tag geschlossen ist.

**Organisationszugriff:** Technik welcher Eigentümer (Organisationen im
Inventar) jede Nutzerart ausleihen kann: Nutzende, Mitglieder, Mitarbeitende
und „Nur-Ausleihe“. Eine leere Liste bedeutet: Es gelten die Standardorganisationen
dieser Nutzerart.

## 5. Inventar-Fotos {#inventar}

Kachel *Inventar-Foto-Einstellungen*.

| Feld | Wirkung |
|---|---|
| Aktiviert | Fotos von Inventarartikeln werden gesucht und angezeigt. |
| Media-Files-Speicherort | Ordner mit den Fotos als Speicherort; geht vor dem Fotoordner darunter. |
| Fotoordner | Pfad, unter dem es **einen Unterordner pro Inventarnummer** gibt, z. B. `/mnt/inventar/OK-001136/`. |
| Unterstützte Bildformate | Dateiendungen, die als Foto gelten. |
| Vorschaubilder neben den Originalen speichern | An: Vorschaubilder landen im Unterordner `.thumbnails` neben den Fotos (Ordner muss beschreibbar sein). Aus: Sie liegen auf dem Server von OK-Tools. |

Unter dem Formular zeigt **Aufgelöster Fotoordner**, welchen Ordner OK-Tools
gerade tatsächlich benutzt und ob es ihn gibt.

## 6. Freistellungen {#freistellungen}

Kachel *Freistellungen-Konfiguration*.

| Feld | Wirkung |
|---|---|
| Status-E-Mails senden | E-Mails an Nutzende über den Stand ihres Videos (hochgeladen, geplant, Sendezeiten). |
| Benachrichtigungen an (Medienanstalten) | Status-E-Mails nur an Nutzende dieser Medienanstalten. Leer: an alle. So bleiben Mails auf den eigenen Kanal beschränkt. |
| Download-Speicherpfad | Wohin Videos aus Nextcloud geladen werden. |
| Nextcloud-Dateien automatisch herunterladen | Ein nach Nextcloud hochgeladenes Video wird ohne Klick heruntergeladen. |
| VideoFile beim Nextcloud-Download anlegen | Nach dem Download erscheint das Video sofort mit Player in der Freistellungsliste. Der Download-Pfad muss dafür in einem Speicherort liegen. |
| Bildschirm-Board-Dauer | Wie lange ein Eintrag auf dem Bildschirm-Board steht, in Sekunden. |
| Gültigkeit des QR-Unterschriftslinks (Minuten) | Wie lange ein QR-Code zum Unterschreiben auf dem Telefon gilt (Standard 10). Gilt für alle QR-Sitzungen. Einen Link, der mehrere Tage offen bleibt, erstellt man nur für eine einzelne Freistellung auf ihrer Seite im Admin („Link für später“). |
| Ort im Freistellungsformular | Ortsname für „Ort, Datum“ auf dem gedruckten Formular. |

### Mediathek-Statistik {#mediathek-statistik}

Aufrufe und Sehdauer der Filme in der Mediathek (PeerTube) sieht nur, wer den
Kanal besitzt. OK-Tools meldet sich dafür einmal mit diesem Konto an und
sammelt die Zahlen dann jede Nacht (03:30 Uhr), für jede Freistellung mit
Mediathek-Link.

Den Mediathek-Link trägt OK-Tools selbst ein: für Filme im Sendeplan und mit
Ausstrahlung nach der Sendung, und jede Nacht (03:00 Uhr) für alle neuen
Freistellungen der letzten 60 Tage ohne Link – über die Freistellungsnummer,
die beim Hochladen in der Mediathek angegeben wird. Steht dieselbe Nummer an
zwei Videos, bleibt der Link leer und muss von Hand eingetragen werden.

| Feld | Wirkung |
|---|---|
| Status | Ob OK-Tools angemeldet ist, als wer, und wann zuletzt gesammelt wurde. Funktioniert die Anmeldung nicht mehr, steht hier der Grund. |
| Mediathek-Login | Der PeerTube-Benutzer, dem der Kanal gehört (bei okmq `admin_okmq`). |
| Mediathek-Passwort | Nur zum Anmelden eintragen und speichern. OK-Tools holt sich damit eigene Zugangs-Tokens und erneuert sie selbst; das Passwort wird **nicht** gespeichert, das Feld ist danach wieder leer. |
| Von der Mediathek abmelden | Löscht die Tokens. Die bisher gesammelten Zahlen bleiben. |

Der erste Lauf liest alles seit der Veröffentlichung jedes Films und dauert
bei einigen hundert Filmen eine Weile; danach werden nur Filme mit neuen
Aufrufen abgefragt. Lehnt die Mediathek die Anmeldung später ab (zum Beispiel
nach einem Passwortwechsel), kommt die Benachrichtigung „Mediathek-Login
funktioniert nicht mehr“: dann Login und Passwort hier neu eintragen.

Die Zahlen stehen unter *Freistellungen → Mediathek-Statistik*: oben Zeitraum
wählen (Standard: dieses Jahr), darunter je Film Zuschauer, angesehene
Stunden, wie viel im Schnitt gesehen wurde und der Anteil „bis zum Ende“
(mindestens 90 % der Länge, über die gesamte Zeit; die Zahl „bis zum Ende“ im
Zeitraum ist daher geschätzt). **CSV** lädt die Liste des Zeitraums herunter.
Nutzer:innen sehen ihre eigenen Zahlen auf dem Dashboard und auf der Seite
jeder Freistellung.

## 7. Mediendateien {#mediendateien}

Kachel *Mediendateien-Konfiguration*.

**Kopieren und Speicher**

| Feld | Wirkung |
|---|---|
| Automatisch kopieren bei Planung | Beim Speichern eines Sendeplans werden die Videos kopiert, und zwar ins Archiv und/oder ins Playout, je nach den zwei Schaltern darunter. Jede Woche bekommt ihre eigene Kopie, auch wenn die Sendung schon in einer früheren Woche lief. Fehlt eine Sendung im Eingang und im Archiv, nimmt OK-Tools eine Datei, die im Archivordner ohne Eintrag liegt, oder die Kopie aus einer alten Playout-Woche (und legt sie gleich ins Archiv). Die Aufgabe gilt nur dann als fehlgeschlagen, wenn im Wochenordner etwas fehlt; Fehler nur beim Archiv stehen im Ergebnis. |
| Wöchentliche Ordner verwenden | Im Playout-Speicher wird pro Woche ein Ordner `JJJJ_KW_WW` angelegt. |
| Archiv geschützt | Dateien im Archiv-Speicher können nicht gelöscht werden. **Anlassen.** |
| Automatisches Löschen aus Custom | Nach dem Kopieren wird das Video aus dem Eingangsspeicher (Typ „Custom“) gelöscht. |
| Benutzerdefinierte Tage für Quellpräferenz | So lange gilt eine Datei im Eingangsspeicher als die aktuelle Fassung. |
| Standard-Playout-Speichername / -pfad | Leer lassen: wird automatisch erkannt. |
| Prüfsumme beim Kopieren verifizieren | Jede Kopie wird mit SHA256 geprüft; für Archivquellen geht mit „MD5 für Archiv“ das schnellere MD5. |
| Unterstützte Videoformate | Dateiendungen, die als Video erkannt werden. |

**Umwandeln und Rendern**

| Feld | Wirkung |
|---|---|
| Overlay-Rendering aktiviert | Text-Overlays auf Videos. |
| HEVC automatisch transkodieren | H.265-Videos werden in H.264 umgewandelt, damit Browser sie abspielen. |
| Encoding-Preset für Umwandlung, Render-Encoding-Preset | Welches Preset (Auflösung, Bitrate) beim Umwandeln bzw. bei „Video rendern“ gilt, z. B. `1080p25_9000k`. Die Presets stehen unter *Video-Kodierungspresets*. |

**Cover**

| Feld | Wirkung |
|---|---|
| Cover-Generierung aktiviert | Cover-Bilder werden aus einem Videobild, den Angaben der Freistellung und dem Logo erzeugt. |
| Cover-Logo / Cover-Logo-Pfad | Logo als PNG mit Transparenz hochladen; der Pfad ist nur die Alternative. Leer: mitgeliefertes Logo. |
| Schriftart Titel / Fließtext | Pfad zu einer `.ttf`-Schrift; leer: Roboto. |
| Cover-Kategoriefarben | Akzentfarbe je Kategorie, z. B. `{"Magazin": "#E6007E"}`. |
| Cover-Vorlagenregeln | Vorlage je Kategorie: `base`, `journal` oder `trailer`, z. B. `{"Trailer": "trailer"}`. |
| Cover-Speicherort, -Unterordner, -Ausgabeverzeichnis | Wohin die Cover geschrieben werden; der Speicherort geht vor dem manuellen Pfad. |

### Cover-Grafiken und Grafikregeln {#cover-grafiken}

Menü *Archiv & Medien* (nur bei **Cover-Generierung aktiviert**):
**Cover-Grafiken**, **Cover-Grafikregeln** und **Cover-Vorlagenregeln**.
Ein Cover entsteht aus einem Standbild des Videos, darüber eine Grafik
(z. B. ein Band oder ein Rahmen aus Canva) mit Titel, Autor und Logo.

**Welche Grafik ein Cover bekommt:** OK-Tools geht die aktiven
**Cover-Grafikregeln** nach **Priorität** durch (kleinere Zahl zuerst); die
erste, die passt, gilt. Passt keine oder hat sie keine aktive Grafik, gelten
die **Cover-Vorlagenregeln** (gezeichnete Vorlagen ohne Grafik: Basis,
Journal, Trailer), danach die Felder in der *Mediendateien-Konfiguration*.

![Formular „Cover-Grafik ändern“: Name, Pool, Grafik und der Textbereich als Vorschau mit rosa Titelfeld und grünem Logo-Feld, darunter Ausrichtung, Vertikal und Farbe](bilder/e10-cover-grafik.jpg "Eine Cover-Grafik: Titel- und Logo-Bereich werden auf der Grafik mit der Maus gesetzt.")

**Cover-Grafik**

| Feld | Wirkung |
|---|---|
| Name, Pool | Der Pool ist ein Gruppenname, z. B. `podcast` oder `mediathek`. Eine Regel kann alle aktiven Grafiken eines Pools nehmen. |
| Grafik (PNG/SVG) | Transparentes PNG oder SVG im Format 16:9, am besten 1280 × 720. Wo die Grafik durchsichtig ist, sieht man das Videobild. |
| Textbereich | Nach dem Speichern erscheint die Grafik: das rosa Feld **Titel-Vorschau** ist der Platz für Titel und Autor, das grüne Feld **LOGO** der Platz für das Logo. Beide mit der Maus verschieben und an der Ecke größer oder kleiner ziehen; **Ecke** setzt das Logo in eine Ecke. Darunter **Ausrichtung** (links, zentriert, rechts), **Vertikal** (oben, Mitte, unten: wo ein kurzer Titel im Feld steht) und die **Farbe** der Schrift. Der Titel wird so groß, wie das Feld erlaubt, und kleiner, statt ein Wort zu trennen. |
| Autor in einem eigenen Feld | Nur im Text des Feldes (JSON), nicht mit der Maus: `"subtitle": {"x": 63, "y": 640, "w": 800, "h": 42}` stellt die Zeile unter dem Titel in ein eigenes Feld, z. B. auf ein zweites Band der Grafik. Die Zahlen sind Pixel bei 1280 × 720. |
| Akzentfarbe | Optional, für Grafiken, die eine Akzentfarbe benutzen. |
| Videobild verwenden | Aus: die Grafik steht auf einfarbigem Grund statt auf dem Videobild (für Grafiken, die das ganze Bild füllen). |
| Videobild abdunkeln | Dunkelt den unteren Teil des Videobilds ab, damit heller Text lesbar bleibt. Aus, wenn der Text auf einer Fläche der Grafik steht. |
| Logo zeichnen, Titel zeichnen | Aus, wenn die Grafik schon ein Logo oder Text enthält. |
| Schrift Titel, Schrift Autor | Eigene Schriften (TTF/OTF) nur für diese Grafik, z. B. die Schrift aus der Canva-Vorlage. Leer: die Schriften der *Mediendateien-Konfiguration*; ohne Schrift Autor gilt die Schrift Titel. |
| Farbe Autor | Farbe der Zeile unter dem Titel. Leer: wie der Titel. |
| Titel in Großbuchstaben | Schreibt den Titel in Großbuchstaben. |
| Kontur um hellen Text | Eine dunkle Kontur um helle Schrift, damit sie auf jedem Videobild lesbar ist. Aus, wenn der Text auf einer eigenen Fläche der Grafik steht. |
| Größte Titelschrift (px) | Obergrenze, damit ein kurzer Titel nicht riesig wird. Leer: so groß, wie das Feld erlaubt. |
| Aktiv | Nur aktive Grafiken kommen auf Cover. Neue Grafiken zuerst ausgeschaltet anlegen und über eine Regel im Modus **Alle** prüfen. |

**Cover-Grafikregel**

| Feld | Wirkung |
|---|---|
| Geltungsbereich, Suchmuster | **Serie**: das Suchmuster (regulärer Ausdruck, Groß- und Kleinschreibung egal) wird mit dem Titel der Freistellung verglichen, z. B. `Merseburg Report`. **Kategorie**: mit dem Namen der Kategorie, z. B. `Heimatdoku`. **Kanal-Standard**: passt immer; als letzte Regel mit hoher Priorität (z. B. 100) anlegen. |
| Pool | Die Regel nimmt alle aktiven Grafiken dieses Pools; neue Grafiken im Pool sind sofort dabei. |
| Grafiken (konkret) | Statt des Pools eine eigene Auswahl. Sind hier aktive Grafiken gewählt, gilt nur diese Auswahl und der Pool nicht. So kann dieselbe Grafik in mehreren Regeln vorkommen; neue Grafiken muss man dann hier ergänzen. |
| Auswahlmodus | **Zufällig**: jede Sendung bekommt eine Grafik, für dieselbe Nummer immer dieselbe. **Alle**: OK-Tools zeichnet alle Grafiken der Regel als Varianten, man wählt eine aus (siehe unten). Wo niemand wählen kann (z. B. Cover für den Programmaustausch), gilt auch hier eine feste Grafik je Nummer. |
| Priorität, Aktiv | Kleinere Zahl zuerst. Spezielle Regeln (eine Serie) vor allgemeinen (Kategorie) vor dem Kanal-Standard. |

**Cover auswählen:** In *Freistellungen* eine Freistellung anhaken, Aktion
**Cover-Varianten erzeugen & auswählen…**, oder im Programmaustausch neben dem
Film **Erzeugen / wählen**. Die Seite zeigt alle Varianten der passenden
Regel; **Als Cover übernehmen** setzt eine davon. Mit **Frame aus dem Video
wählen** oder **Genauer Zeitpunkt** ein anderes Videobild nehmen, die
Varianten werden damit neu gezeichnet.

**Cover-Vorlagenregeln** (ohne Grafik) funktionieren wie die Grafikregeln,
nur mit einer gezeichneten **Vorlage**: **Basis**, **Journal** (große
Folgennummer, für Serien) oder **Trailer**, und optional
**Theme-Überschreibungen** wie `{"accent": "#FF6B00"}`.

### Speicherorte und Netzwerkfreigaben {#speicherorte}

Menü *Archiv & Medien → Speicherorte*. Ein Speicherort ist ein Ordner, in dem
Videos liegen (Archiv, Playout, Eingang). Er kann auf zwei Arten auf den Server
kommen:

- **Von Hand eingebunden** (bisheriger Weg): Der Server-Betreuer hat den Ordner
  auf dem Server eingebunden, im Feld *Pfad* steht, wo er liegt (z. B.
  `/mnt/nas/archiv`).
- **Vom Server eingebunden**: Ein Superuser trägt die Netzwerkfreigabe im
  Abschnitt *Verbindung* ein, der Server bindet sie selbst ein, prüft sie jede
  Minute und verbindet sie nach einem Ausfall neu. Niemand muss sich dafür auf
  dem Server anmelden.

![Liste der Speicherorte mit der Spalte Verbindung: ein Speicher verbunden, einer mit Fehler](bilder/e06-speicherorte-liste.jpg "Speicherorte: die Spalte Verbindung zeigt den Status und den Grund eines Fehlers.")

**Verbindung** (nur Superuser; andere sehen die Felder nur):

| Feld | Wirkung |
|---|---|
| Verbindung | *Netzwerkfreigabe (SMB / Windows)*, *Netzwerkfreigabe (NFS)* oder *Andere Festplatte am Server*. *Von Hand eingebunden* lässt alles wie bisher. |
| Netzwerkadresse | So wie gewohnt: `\\nas\Freigabe\Ordner`, `smb://nas/Freigabe`, `nas:/export` oder `/mnt/platte`. Die Art richtet sich nach der Adresse. Einen Laufwerksbuchstaben (`Z:`) gibt es nur am Windows-PC, er geht hier nicht. |
| Benutzername, Domäne, Passwort | Anmeldung an der Freigabe (nur SMB). Leer: Gastzugang. `DOMÄNE\benutzer` geht auch. Das Passwort wird verschlüsselt gespeichert und nie wieder angezeigt; leer lassen behält das gespeicherte. |
| SMB-Version | *Automatisch* reicht fast immer: Antwortet ein altes NAS nicht, nimmt der Server SMB 2.0. |
| Nur lesen | OK-Tools kann auf diesem Speicher nichts kopieren, rendern oder löschen. Für ein Playout-Ziel ausgeschaltet lassen. |

Der *Pfad* wird dann automatisch gesetzt (`/srv/oktools/volumes/<name>`).

![Abschnitt Verbindung mit Netzwerkadresse, Benutzername und leerem Passwortfeld](bilder/e07-speicherort-verbindung.jpg "Verbindung: Das gespeicherte Passwort wird nicht angezeigt.")

**Verbindungsstatus** zeigt, was der Server zuletzt gemeldet hat: grün
*Verbunden* mit freiem Speicher, gelb *Wartet auf den Server* (gerade
gespeichert, der Server verbindet innerhalb einer Minute), rot *Fehler* mit dem
Grund in Worten, z. B. „Zugriff verweigert: Benutzername oder Passwort falsch“
oder „NAS antwortet nicht – ausgeschaltet, falsche Adresse …“. Dieselbe Spalte
steht in der Liste der Speicherorte. **Jetzt prüfen** liest den Speicher sofort
und aktualisiert den Status.

![Verbindungsstatus mit Fehler „Zugriff verweigert“ und dem Speicher-Agenten](bilder/e08-speicherort-status.jpg "Verbindungsstatus: der Grund des Fehlers in Worten.")

Fällt ein verbundener Speicher aus, kommt sofort die Aufgabe
„Netzwerkfreigabe verloren“ (unter *Benachrichtigungen* abonnieren, Modul
Mediendateien). Ist er wieder da, erledigt sie sich von selbst, und im Verlauf
steht „Netzwerkfreigabe wieder da“.

!!! hinweis ""
    Steht unter *Speicher-Agent auf dem Server* „hat sich noch nie gemeldet“
    oder „keine Meldung seit …“, ist der Helfer auf dem Server nicht
    eingerichtet oder läuft nicht. Das richtet der Server-Betreuer einmal ein
    (`deployment/scripts/install-storage-agent.sh`, braucht root).

Einen Speicherort ausschalten (*Aktiv* aus) oder löschen trennt die Freigabe
auf dem Server. Läuft gerade eine Kopie davon, wartet der Server damit, bis sie
fertig ist.

## 8. Planung {#planung}

Kachel *Planungskonfiguration*.

**Sendeblöcke.** Im Bereich *Sendeblöcke* stehen zusammen die Sendeblöcke eines
Tages, die Farbe je Wochentag und eine Vorschau der Woche. Sendeblöcke sind zum
Beispiel ein Tagesblock 10:00–14:00 und ein Abendblock 18:00–22:00 (Name,
Beginn, Ende). Ein Ende vor oder gleich dem Beginn liegt nach Mitternacht.
Blöcke dürfen aneinanderstoßen, sich aber nicht überschneiden; die Seite lässt
das nicht speichern. Der Schlüssel entsteht beim Anlegen aus dem Namen und
bleibt beim Umbenennen gleich. Ohne Sendeblöcke hat der Tag einen Block
„Sendeblock“ von Sendebeginn bis Sendeschluss aus den Einstellungen der
Organisation. Der Planungskalender zeigt alle Blöcke; „außerhalb des Blocks“,
freie Zeit, große Lücken und die Wochenstatistik zählen alle Blöcke zusammen,
und automatisch gesetzte Beiträge überspringen die Pause zwischen zwei Blöcken.

**Farbe je Wochentag.** Je Wochentag eine Farbe (Farbwähler in einer Reihe),
voreingestellt Montag blau, Dienstag rot, Mittwoch grün, Donnerstag orange,
Freitag lila, Samstag gelb, Sonntag türkis. Alle Blöcke eines Tages erscheinen
im Playout-Kalender in dieser Farbe; ein Block über Mitternacht behält die
Farbe seines Plantags. Der Planungskalender zeigt die Farbe als Linie unter
dem Wochentag.

**Vorschau im Playout.** Darunter zeigt eine Tabelle die kommende Woche so, wie
das Playout sie bekommt: je Block eine Zeile, je Wochentag eine Spalte, jedes
Feld in der Farbe des Wochentags mit dem Namen („Prime 18-20 Mo 21.12.2026“)
und der Zeit. Ohne Sendeblöcke steht dort der eine „Sendeblock“. Die Vorschau
ändert sich sofort beim Ändern einer Farbe, eines Namens oder einer Zeit und
beim Hinzufügen oder Löschen eines Blocks; übernommen wird erst mit
*Speichern*.

**Playout-Import und Sendeplan.** Im Tagesplan schicken die Knöpfe
*Metadaten senden* und *Sendeplan senden* die Angaben der geplanten Videos und
den Tagesplan an das Playout. Jeder Sendeblock geht als eigener Block mit genau
seinem Beginn und Ende und dem Namen mit Wochentag und Datum
(„Abendblock Do 17.12.2026“) und in der Farbe seines Wochentags. Ein
Beitrag gehört zu dem Block, in dem er beginnt, und darf über dessen Ende
hinauslaufen. Beiträge, die außerhalb aller Blöcke beginnen, gehen wie bisher
außerhalb der Blöcke mit; ein solcher Beitrag ohne Startzeit wird nicht
gesendet und als Problem angezeigt. Jeder Beitrag behält seine Startzeit,
Lücken füllt das Playout. Erneutes Senden ersetzt die Blöcke des Tages; ein
Block ohne Beiträge an diesem Tag wird leer gesendet und damit im Playout
gelöscht. Unter der Liste steht danach, was das Playout übernommen hat und
welche Beiträge es nicht übernehmen konnte, mit Grund (z. B. Überschneidung,
Jugendschutz).

Jeder Beitrag geht mit der Länge der Datei, die das Playout bekommt: die von
Hand als Hauptversion markierte, sonst die neueste (z. B. die gerenderte
`…_v1.mp4` mit Intro und Abspann). Mit derselben Länge rechnet der Tagesplan.
Wurde die Datei nach dem Speichern länger oder kürzer, zeigt der Tagesplan die
neue Länge mit dem Hinweis „Dauer geändert: 19:29 → 19:43 (neue Datei …)“,
verschiebt die automatisch gesetzten Zeiten und zeigt neue Überschneidungen
rot; von Hand gesetzte Zeiten bleiben. Speichern übernimmt die neue Länge.
Überschneiden sich Beiträge mit diesen Längen, wird der Tag nicht gesendet;
unter der Liste steht, welcher Beitrag in welchen hineinläuft und ob die Datei
länger ist als im Plan.

**Zeitraum senden / exportieren.** Der Knopf oben im Kalender (neben
*Programm-Mail*) sendet oder exportiert mehrere Tage auf einmal, höchstens 62.
Von/Bis wählen (Vorgabe: heute bis in 7 Tagen; Knöpfe *diese Woche*,
*nächste Woche*, *nächste 4 Wochen*), dann ankreuzen: *Metadaten senden*,
*Sendeplan senden*, *JSON exportieren* (eine Datei mit allen Tagen, jeder Tag
wie beim Export im Tagesplan). *Prüfen* sendet nichts und zeigt je Tag die
Beiträge, die Blöcke und ob der Tag bereit ist. Tage ohne Plan oder mit leerem
Plan werden übersprungen, damit ihre Blöcke im Playout bleiben (im Tagesplan
löscht das Senden eines leeren Tages die Blöcke). Ein Tag mit Überschneidung
wird nicht gesendet, geänderte Dateilängen stehen als Hinweis dabei. *Senden*
schickt die Tage nacheinander genauso wie die Knöpfe im Tagesplan und zeigt je
Tag das Ergebnis; schlägt ein Tag fehl, gehen die übrigen trotzdem raus.

| Feld | Wirkung |
|---|---|
| Playout-Import-URL, API-Schlüssel, Zeitüberschreitung | Adresse und Schlüssel des Playout-Servers für die Video-Angaben. |
| Playout-URL für fehlende Metadaten | Wo das Playout Dateien ohne Angaben meldet; leer: Import-URL mit `/missing`. |
| Periodische Prüfung auf fehlende Metadaten, Prüfintervall, Seitengröße | OK-Tools fragt regelmäßig nach Dateien, die noch Angaben brauchen. |
| Playout-Sendeplan-URL | Wohin der Tagesplan geschickt wird. |

**Programm-Mail.** Empfänger und Texte der wöchentlichen Programm-Mail (Menü
*Weitere → Programm-Mail*).

| Feld | Wirkung |
|---|---|
| Empfänger, BCC | Eine Adresse pro Zeile. BCC für Verteiler, damit niemand die anderen Adressen sieht. |
| Absender, Antwort an | Leer: Standardabsender des Servers bzw. die Person, die sendet. |
| Betreff, Betreff bei Änderungen | Platzhalter `{von}`, `{bis}`, `{name}`; bei Änderungen zusätzlich `{betreff}`. Text ohne Platzhalter wie „ÄNDERUNG: “ wird vor den normalen Betreff gesetzt. |
| Text vor / nach dem Programm, Text bei Änderung | Das Programm steht zwischen dem Text davor und danach. `{name}` ist die sendende Person. |

**Anchor-Render.** Erzeugt aus einem geplanten Tag eine Programmvorschau.
URL, API-Schlüssel und Timeout des Renderers; Länge des Clips je Beitrag;
Dateiname (`{number}`, `{date}`) und Zielordner im Playout; Platzhaltervideo
und Regeln für Beiträge ohne Video (z. B. Live-Sendungen).

!!! hinweis ""
    Planung, Anchor und Reel-Studio sprechen mit Servern im Sendenetz. Adressen
    und Schlüssel bekommt man vom Betreuer des Playouts.

## 9. Austausch {#austausch}

Kachel *Austausch-Konfiguration*.

| Bereich | Wirkung |
|---|---|
| Nextcloud-Einstellungen | Adresse, Benutzer und App-Passwort des Dienstkontos, mit dem OK-Tools die Austauschordner liest. |
| Ordner-Muster | Wie Kanal- und Austauschordner heißen; `{channel}` wird durch den Kanalnamen ersetzt. |
| Synchronisierung | Wie viele Tage zurück und wie viele Datumsordner durchsucht werden; in welchen Nextcloud-Ordnern Kanäle liegen; welche Kanäle synchronisiert bzw. übersprungen werden; welche Kanäle wie das eigene Bundesland behandelt werden. Den Zeitplan steuert die periodische Aufgabe `sync_exchange_folders`. |
| Speicher | Speicherort für importierte Dateien; leer: wird automatisch angelegt. |
| Auto-Import | Importierte Beiträge kommen automatisch in die PeerTube-Warteschlange. |
| Export zum Server | Ziel des Exports (Nextcloud oder Netzwerkfreigabe), Pfade, Windows-Pfad für `files.txt`, Standard-Medienanstalt, Ordner mit unsignierten Freistellungen, Vorschaubilder. |
| Absicherung des Exports | Schutz vor einem hängenden Speicher: Kopieren in Stücken, Abbruch bei Stillstand, Aufräumen alter `.tmp_`-Dateien, Ersatzquelle, kein doppelter Export. **Standardwerte lassen**, außer Exporte brechen oft ab. |

In der Tabelle **Kanal-Zugänge** unten im Formular stehen pro Kanal die Adresse
und der Token der OK-Tools-Schnittstelle anderer Kanäle.

## 10. Werkzeuge, Reel-Studio und Instagram {#werkzeuge}

Kachel *Werkzeuge-Konfiguration*.

| Bereich | Wirkung |
|---|---|
| Lager | Wo hochgeladene und erzeugte Dateien der Werkzeuge liegen; maximale Upload-Größe in MB. |
| Erlaubte Formate | Dateiendungen für Bilder, Videos und Audio. |
| FFmpeg | Pfade zu `ffmpeg` und `ffprobe`; nur ändern, wenn der Server-Betreuer es sagt. |
| Audio-Normalisierung | Ein- und Ausgabeordner, Standard-Preset und Bitrate, Modell für die Rauschentfernung. |

### Reel-Studio {#reel-studio}

Das Reel-Studio erscheint nur, wenn **Reel-Studio aktiviert** an ist **und**
URL und API-Schlüssel eingetragen sind.

![Abschnitt Reel-Studio mit Schalter, URL und leerem Feld für den API-Schlüssel](bilder/e05-werkzeuge-reel-studio.jpg "Reel-Studio: Der gespeicherte API-Schlüssel wird nicht angezeigt.")

| Feld | Wirkung |
|---|---|
| Reel-Render-URL, API-Schlüssel, Timeout | Adresse und Schlüssel des Renderers. Timeout großzügig lassen (360 s). |
| Ausgabedateinamen-Muster | Vorschlag für den Dateinamen, mit `{number}` und `{date}`. |
| Mediathek-Zeile 1 und 2 | Standardtext der Mediathek-Plakette im Reel. |
| Ausgabespeicher, Unterverzeichnis | Wohin fertige Reels geschrieben werden. |
| Tägliche Reel-Erinnerung, Empfänger, Uhrzeit | Morgens eine E-Mail mit den Reels des Tages. Zur selben Uhrzeit werden freigegebene Reels veröffentlicht. |

### Instagram {#instagram}

Erscheint erst, wenn das Reel-Studio eingerichtet ist.

| Feld | Wirkung |
|---|---|
| Instagram-Posting aktiviert | Für jedes Reel wird ein Post-Entwurf angelegt; freigegebene Posts werden zur Uhrzeit der Reel-Erinnerung veröffentlicht. Aus: Die E-Mail bringt den Download-Link und den fertigen Beitragstext (Vorlage mit Sendetermin, Mediathek-Link und Hashtags, dazu die Collab-Konten) zum Kopieren, z. B. in den Planer der Meta Business Suite. |
| Instagram-API, Version | Instagram-Login (`graph.instagram.com`, Token gilt 60 Tage und wird automatisch erneuert) oder Facebook-Login. |
| Konto-ID, Zugriffstoken | Aus der Meta-App des Kontos. Der Token wird nie angezeigt; „Token erneuert am“ zeigt die letzte Erneuerung. |
| Bildunterschrift (Vorlage) | Platzhalter `{hook}` (der Hook aus dem Reel), `{titel}`, `{untertitel}`, `{beschreibung}`, `{autor}`, `{sendetermin}`, `{uhrzeit}`, `{mediathek}`, `{hashtags}`. Zeilen, deren Platzhalter leer sind, entfallen. Wird die Bildunterschrift zu lang, endet die Beschreibung am letzten passenden Satzende. `{sendetermin}`, `{uhrzeit}` und `{mediathek}` bleiben im Entwurf stehen und werden erst beim Veröffentlichen eingesetzt, mit dem dann aktuellen Sendeplan. |
| Feste Hashtags | Kommen in jedem Post nach den Tags der Freistellung dazu, z. B. `#OKMQ #Merseburg #Saalekreis`; doppelte entfallen. Instagram erlaubt höchstens 5 Hashtags je Post: Die festen bekommen immer ihren Platz, Tags der Freistellung füllen den Rest. Darum höchstens 3 feste Hashtags eintragen. |
| Auch im Feed zeigen | Aus: Das Reel erscheint nur im Reels-Tab. |
| Auch auf Facebook veröffentlichen, Facebook-Seiten-ID | Nach Instagram wird dasselbe Reel auf der Facebook-Seite veröffentlicht, mit derselben Bildunterschrift und demselben Titelbild-Frame, ohne Collab-Konten. Nur mit Facebook-Login; der Token braucht `pages_show_list`, `pages_read_engagement` und `pages_manage_posts` für die Seite. Facebook nimmt Reels von 3 bis 90 Sekunden und höchstens 30 am Tag; andere gehen nur auf Instagram (Hinweis beim Freigeben). Schlägt Facebook fehl, bleibt der Instagram-Post unberührt; in der Liste *Tagesgeschäft → Reels (Instagram/Facebook)* schickt **Erneut auf Facebook veröffentlichen** das Reel noch einmal. |
| Verbindung | **Verbindung testen** prüft Konto-ID und Token bei Instagram, ohne etwas zu veröffentlichen, und mit Facebook auch die Seite. |

### Meta-App einrichten: Instagram und Facebook anbinden {#meta-app}

Einmalig je Sender. Danach veröffentlicht OK-Tools freigegebene Reels auf
Instagram und, wenn gewünscht, direkt danach auf der Facebook-Seite. Die
Instagram-Schnittstelle selbst kann ein Reel nicht auf Facebook teilen (der
Schalter „Auch auf Facebook teilen“ der App gilt nicht für Posts über die
Schnittstelle), darum wird es auf der Seite ein zweites Mal veröffentlicht.

**Voraussetzungen**

- Ein professionelles Instagram-Konto (Business oder Creator), das mit der
  Facebook-Seite des Senders verknüpft ist.
- Ein Meta-Business-Portfolio, dem Seite und Instagram-Konto gehören; Sie
  haben darin volle Rechte.
- OK-Tools ist unter einer öffentlichen https-Adresse erreichbar
  (`SITE_BASE_URL`): Instagram und Facebook laden das Video von dort.
- Das Reel-Studio ist eingerichtet, sonst fehlt der Abschnitt Instagram.

!!! hinweis ""
    Nur Instagram ohne Facebook-Seite geht auch: In der Meta-App „Instagram
    Login“ wählen und in OK-Tools **Instagram-API: Instagram-Login**. Der Token
    gilt dann 60 Tage und wird automatisch erneuert. Reels auf Facebook gibt es
    nur mit Facebook-Login, wie unten beschrieben.

**1. App anlegen.** Auf [developers.facebook.com](https://developers.facebook.com)
unter **Meine Apps → App erstellen** eine App vom Typ **Business** anlegen
und dem Business-Portfolio des Senders zuordnen.

**2. Anwendungsfälle.** Im Dashboard **Anwendungsfälle hinzufügen**:
„Messaging und Content auf Instagram verwalten“ und „Alles auf deiner Seite
verwalten“. Im zweiten unter **Anpassen → Berechtigungen und Features** bei
`pages_manage_posts` auf **Hinzufügen** klicken („Bereit zum Testen“ genügt).

**3. App-Einstellungen → Allgemein.** App-Domain (z. B. `portal.example.de`),
**URL zur Datenschutzrichtlinie** und **Anleitung zur Datenlöschung**
(beides `https://<portal>/privacy_policy/`), Kategorie „Business und Seiten“,
ein quadratisches App-Symbol (ab 1024 × 1024) und die Kontaktdaten des
Datenschutzbeauftragten (oder des Vereins). Bei **Country** das richtige
Land wählen. Speichern.

**4. Weiterleitungs-URL.** Unter **Anwendungsfälle → Instagram → Anpassen →
API setup with Unified login** bei **Neue Weiterleitungs-URL registrieren**
`https://<portal>/` eintragen und speichern.

**5. Login-Konfiguration.** **Facebook Login for Business → Konfigurationen
→ Konfiguration erstellen** (nicht „Mit Vorlage“):

- Login-Variante **Allgemein**, Zugriffstoken **Systemnutzer-Zugriffstoken**,
  Ablauf **Nie**;
- Assets: **Seiten** und **Instagram-Konten**;
- Berechtigungen: `instagram_basic`, `instagram_content_publish`,
  `instagram_manage_comments`, `instagram_manage_messages`,
  `instagram_manage_contents`, `pages_show_list`, `pages_read_engagement`,
  `pages_manage_posts`. `instagram_manage_contents` braucht nur, wer Posts
  auf Instagram wieder [zurückziehen](../beitraege/#zurueckziehen) will; ein
  Zugang ohne dieses Recht veröffentlicht trotzdem. Wird es später ergänzt,
  die Schritte 6 und 7 wiederholen (neuer Token).

Die **Konfigurations-ID** notieren. Der Instagram-Assistent meldet danach
„Keine kompatiblen Konfigurationen“ und bietet kein „Token generieren“ an,
weil die Konfiguration auch Seiten enthält. Das ist richtig so; der Token
entsteht in den nächsten zwei Schritten.

**6. Anmelden.** Diese Adresse im Browser öffnen, in dem Sie bei Facebook
angemeldet sind (`<App-ID>`, `<Konfigurations-ID>` und `<portal>` ersetzen):

    https://www.facebook.com/dialog/oauth?client_id=<App-ID>&config_id=<Konfigurations-ID>&display=popup&override_default_response_type=true&redirect_uri=https://<portal>/&response_type=code

Im Dialog das Business-Portfolio, **die Facebook-Seite** und **das
Instagram-Konto** auswählen und alle Berechtigungen bestätigen. Danach landet
der Browser auf `https://<portal>/?code=…`. Den Wert nach `code=` (bis vor
`#`) kopieren.

**7. Code gegen den Token tauschen.** Der Code gilt etwa 10 Minuten. Den
App-Geheimcode finden Sie unter **App-Einstellungen → Allgemein**. Auf einem
Rechner mit `curl` (in einer Zeile):

    curl "https://graph.facebook.com/v27.0/oauth/access_token?client_id=<App-ID>&client_secret=<App-Geheimcode>&redirect_uri=https://<portal>/&code=<Code>"

Die Antwort enthält `access_token`: das ist der Token für OK-Tools. Er läuft
nicht ab. Kontrolle (Seite und verknüpftes Instagram-Konto):

    curl "https://graph.facebook.com/v27.0/me/accounts?fields=id,name,instagram_business_account&access_token=<Token>"

`id` ist die **Facebook-Seiten-ID**, `instagram_business_account.id` die
**Instagram-Konto-ID**. Ist die Liste leer, wurde in Schritt 6 keine Seite
ausgewählt.

!!! warnung ""
    App-Geheimcode und Token sind Zugangsdaten: nicht per E-Mail oder Chat
    weitergeben und nirgends speichern außer im Feld „Zugriffstoken“.

**8. In OK-Tools eintragen.** **Konfiguration → Werkzeuge → Instagram**:
Instagram-Posting aktiviert, **Instagram-API: Facebook-Login**, Version
`v27.0`, Konto-ID, Zugriffstoken, **Auch auf Facebook veröffentlichen** und
die Facebook-Seiten-ID. Speichern und **Verbindung testen**: Es müssen das
Instagram-Konto und die Facebook-Seite erscheinen.

**9. App veröffentlichen.** Links **Veröffentlichen → Veröffentlichen**
(Live-Modus). Solange die App im Entwicklungsmodus („Unveröffentlicht“) ist,
sehen nur Personen mit einer Rolle in der App die Reels auf der Facebook-Seite;
alle anderen sehen ein schwarzes Bild. Instagram betrifft das nicht. Mit dem
Wechsel werden auch die bereits veröffentlichten Reels sichtbar.

**Typische Probleme**

| Meldung oder Beobachtung | Ursache und Abhilfe |
|---|---|
| „No access to the Facebook page“ beim Verbindungstest, `me/accounts` leer | Die Konfiguration enthält keine Seiten oder beim Anmelden wurde keine Seite gewählt: Schritt 5 prüfen, Schritte 6–8 wiederholen. |
| Facebook zeigt den Reel nur dem eigenen Konto | App im Entwicklungsmodus: Schritt 9. |
| „Facebook nimmt Reels von 3 bis 90 Sekunden an“ | Das Reel ist zu lang; es geht nur auf Instagram. |
| Systemnutzer erscheint nicht unter Unternehmenseinstellungen → Systemnutzer | Normal: Meta legt ihn beim Anmelden (Schritt 6) selbst an. Rechte ändern Sie über die Konfiguration und eine neue Anmeldung, nicht dort. |
| Neuer Token nötig (Seite gewechselt, Rechte geändert) | Schritte 6–8 wiederholen; der alte Token bleibt bis zum Ersetzen gültig. |

### Posts: Instagram, Facebook, Website und Mastodon {#beitraege}

Nur wenn das Modul Posts aktiv ist (`BEITRAEGE_ENABLED` in der `.env`).
Wie Posts geschrieben und freigegeben werden, steht im Kapitel
[Posts](../beitraege/).

**Post-Konfiguration** (Kachel):

| Feld | Wirkung |
|---|---|
| Autorinnen und Autoren | Wer Posts schreiben darf (am Handy und per E-Mail). Zur Auswahl stehen aktive Mitarbeitende mit Name und E-Mail; gespeichert wird das als Gruppe „Posts schreiben“ mit dem Recht „Post hinzufügen“. |
| Auf Instagram / Facebook veröffentlichen | Nutzen Konto, Seite und Token aus dem Abschnitt Instagram oben (Facebook nur mit Facebook-Login und Seiten-ID). |
| Auf der Website veröffentlichen, WordPress-Adresse, -Benutzer, -Anwendungspasswort | Die WordPress-Website des Senders. Das Anwendungspasswort legen Sie in WordPress unter *Benutzer → Profil → Anwendungspasswörter* an; der Benutzer braucht das Recht, Posts zu veröffentlichen. Posts erscheinen dort sofort, mit Titelbild und Galerie. |
| Kommentare auf der Website erlauben | Aus (Standard): Posts werden mit geschlossenen Kommentaren und Pingbacks angelegt. Ein: Kommentare sind offen, wie in WordPress eingestellt. Gilt für neue Posts; bei schon veröffentlichten ändern Sie es in WordPress. |
| Auf Mastodon veröffentlichen, Mastodon-Server, -Zugriffstoken | Das Mastodon-Konto des Senders, z. B. auf `https://digitalcourage.social`. Das Token legen Sie in Mastodon an, angemeldet mit dem Konto des Senders: *Einstellungen → Entwicklung → Neue Anwendung*, Name z. B. „OK-Tools“, Berechtigungen nur **write:statuses**, **write:media** und **read:accounts** (die übrigen Häkchen entfernen), speichern, die Anwendung öffnen und **Dein Zugriffstoken** kopieren. Es läuft nicht ab; wer es löschen will, löscht die Anwendung in Mastodon. |
| Sichtbarkeit auf Mastodon | **Öffentlich** (Standard) oder **Still öffentlich**: Follower und das Profil zeigen den Post, die öffentlichen Timelines und Trends nicht. |
| Zeichen / Fotos je Mastodon-Post | Grenzen des Servers (meist 500 Zeichen und 4 Fotos). **Verbindungen testen** liest sie vom Server. Links zählen 23 Zeichen. Ist der Text länger, lässt sich der Post nicht freigeben; weitere Fotos fehlen auf Mastodon, die Prüfseite sagt das. |
| Freigabe per E-Mail | Freigebende bekommen eine E-Mail mit persönlichem Link zur Prüfseite (ohne Anmeldung, 7 Tage gültig). Aus: nur die Benachrichtigung in OK-Tools. |
| Posts per E-Mail, Adresse für Posts, Code im Betreff | Mitarbeitende schicken Text und Fotos an diese Adresse; der Code muss im Betreff stehen (Absenderadressen lassen sich fälschen). Übernommen werden nur E-Mails von Personen mit dem Recht „Post hinzufügen“; alle anderen werden ohne Antwort ignoriert. Wer das Recht hat, aber den Code vergessen oder einen alten benutzt hat, bekommt eine kurze Nachricht ohne den Code. Den Code ändern, wenn jemand das Team verlässt oder er nach außen gelangt ist; er gilt ab der nächsten Abholung (5 Minuten). Am besten ein eigenes Postfach nur dafür anlegen. |
| IMAP-Server, -Port, -Benutzer, -Passwort, -Ordner | Zugang zu diesem Postfach (IMAP über SSL, Port 993). Gelesene E-Mails werden als gelesen markiert. |
| Verbindung | **Verbindungen testen** prüft Website, Instagram, Facebook, Mastodon und das Postfach, ohne etwas zu veröffentlichen. |

**Themen** (*Einstellungen & Stammdaten → Themen*): Jeder Post gehört zu
einem Thema; „Aktuell“ ist für alles, was in kein anderes passt.

| Feld | Wirkung |
|---|---|
| Hashtags | Kommen in jeden Instagram-, Facebook- und Mastodon-Text des Themas. Instagram erlaubt höchstens 5 Hashtags je Post; auf Mastodon finden Menschen Posts vor allem über Hashtags. |
| Signatur auf Instagram / Facebook / Website / Mastodon | Letzte Zeilen des Textes auf der jeweiligen Plattform, z. B. „Mehr dazu: Link in Bio“. |
| WordPress-Kategorien, -Schlagwörter | Namen, durch Komma getrennt; fehlende legt OK-Tools auf der Website an. |
| Instagram / Facebook / Website / Mastodon voreingestellt | Welche Plattformen beim Schreiben angehakt sind. |
| Reihenfolge | Reihenfolge der Themen in der Auswahl beim Schreiben (kleinere Zahl zuerst); in der Liste direkt änderbar. |
| Freigebende | Wer Posts dieses Themas freigeben darf. Zur Auswahl stehen nur aktive Mitarbeitende (mit Name und E-Mail). |

**Rechte**: Schreiben dürfen die **Autorinnen und Autoren** der
Post-Konfiguration, außerdem Superuser und alle, die das Recht „Post
hinzufügen“ auf anderem Weg haben (*Nutzer & Projekte*). Freigeben dürfen die
**Freigebenden** eines Themas und alle mit dem Recht „Darf Posts aller Themen
freigeben“. Eine Freigabe genügt.

Die periodischen Aufgaben „Posts: freigegebene Posts veröffentlichen“
und „Posts: per E-Mail gesendete Posts abholen“ laufen alle 5 Minuten;
sie werden beim Speichern der Post-Konfiguration eingerichtet.

### Jahresrückblick {#jahresrueckblick}

Nur wenn das Modul aktiv ist (`RUECKBLICK_ENABLED` in der `.env`). Wie die
Karten erstellt und verschickt werden, steht im Kapitel
[Jahresrückblick](../jahresrueckblick/).

**Einstellungen Jahresrückblick** (Kachel):

| Feld | Wirkung |
|---|---|
| Jahr | Für dieses Jahr werden die Karten erstellt. Im nächsten Jahr einfach das neue Jahr eintragen. |
| Website auf den Karten | Steht unten auf jeder Karte, z. B. `okmq.de`. Leer: aus der Website der Organisationskonfiguration. |
| Ausstrahlungen zählen | Standard: an. Aus für einen Kanal, der seine Ausstrahlungen nicht in OK-Tools führt: neue Filme sind dann die im Jahr angelegten Freistellungen, die bestätigt sind oder ein Video haben, es gibt keine Karten zur Sendezeit, und Karten bekommt jede:r mit neuem Film, Ausleihe oder Raumbuchung im Jahr (siehe [Jahresrückblick](../jahresrueckblick/#ohne-ausstrahlungen)). |
| Auf dem Dashboard ab / bis | In diesem Zeitraum sehen Nutzer:innen mit Rückblick einen Hinweis auf ihrem Dashboard. Ohne „ab“ kein Hinweis. |
| Betreff der E-Mail | Betreff der E-Mail mit den Karten, anfangs der Standardbetreff. Platzhalter wie im Text. |
| Text der E-Mail | Die ganze E-Mail zum Ändern, anfangs der Standardtext; Links (z. B. zu Instagram) einfach hineinschreiben. Platzhalter: `{name}` Vorname, `{year}`, `{organization}`, `{story_url}` 9:16, `{wide_url}` 16:9, `{zip_url}` ZIP, `{page_url}` Seite mit Formatwahl. Mindestens einer der Links muss bleiben. Geleert: wieder der Standardtext. |


## 11. Benachrichtigungen {#benachrichtigungen}

**Benachrichtigungs-Konfiguration** (Kachel): Hauptschalter für alle
Benachrichtigungen, Uhrzeit der Tagesübersicht und wie viele Tage alte
Ereignisse aufbewahrt werden (Standard 90).

**Benachrichtigungseinstellungen** (Kachel, nur Superuser): Jede automatische
Prüfung lässt sich einzeln ausschalten und einstellen.

![Benachrichtigungseinstellungen mit Prüfungen nach Modul und ihren Parametern](bilder/e04-benachrichtigungen.jpg "Benachrichtigungseinstellungen: links die Prüfung, rechts ihre Parameter.")

- **Häkchen weg:** Die Prüfung läuft gar nicht und ist für niemanden sichtbar.
  Ausschalten, was der Kanal nicht macht.
- **Parameter** rechts: Fristen in Tagen oder Stunden, Vorlauf vor der
  Sendung, Grenzwert für freien Speicherplatz, beobachtete Speicherorte.
- Unten **Speichern**; die Änderung gilt ab der nächsten Prüfung.

Wer welche Benachrichtigungen bekommt, wählt jede Person selbst unter *Meine
Abonnements*. Admins sehen und ändern alle Abos unter
*Benachrichtigungsabonnements*. *Benachrichtigungs-Ausblendungen* listet
Einträge, bei denen jemand „nicht mehr melden“ gewählt hat; einen Eintrag
löschen, damit er wieder gemeldet wird.

## 12. Stammdaten {#stammdaten}

Listen, die in Auswahlfeldern anderer Seiten erscheinen. Neue Einträge über
**Hinzufügen** oben rechts in der jeweiligen Liste.

| Menüpunkt | Wofür | Hinweis |
|---|---|---|
| Kategorien (Freistellungen) | Kategorien von Beiträgen | Die „Numerische ID“ wird beim Import aus anderen Systemen gebraucht. |
| Jugendschutz-Sendezeitfenster | Wann Beiträge einer Jugendschutzkategorie laufen dürfen | „Fenster erzwingen“ aus: zu jeder Zeit erlaubt. Eine Endzeit vor der Startzeit reicht über Mitternacht (22:00 bis 06:00). |
| Etikettenformate | Etikettengrößen im Druckdialog | Breite, Höhe, Abstand; der „Schlüssel“ steht in Druck-Links und sollte nicht geändert werden. |
| Kategorien (Inventar) | Kategorien von Inventarartikeln | |
| Inventarnummernkreis | Präfix und Stellenzahl der Inventarnummern, z. B. `OK-` mit 6 Stellen | Inaktive Nummernkreise werden beim Import abgelehnt. |
| Projektkategorien, Zielgruppen | Auswahl in Projekten | |
| Video-Kodierungspresets | Auflösung, Bildrate, Codec und Bitrate zum Umwandeln und Rendern | Der Name (z. B. `1080p25_9000k`) wird in den Mediendateien-Einstellungen eingetragen. |
| Video-Presets, Preset-Overlays | Intro, Outro und Text-Einblendungen für das Overlay-Rendering | Nur nötig, wenn Overlay-Rendering genutzt wird. |
| Instagram-Partner | Partner, deren Konten bei passenden Reels als Collab eingeladen werden | Nur sichtbar, wenn Instagram-Posting an ist. Stichwörter werden in Titel und Beschreibung gesucht; Konten ohne @. Zuerst eingeladen wird das Instagram-Konto aus dem Profil der Autorin bzw. des Autors (Feld „Instagram-Konto“); höchstens 3 Konten. |

## 13. System und was nur der Server-Betreuer einstellt {#system}

**Periodische Aufgaben** (*System → Periodische Aufgaben*, nur Superuser):
Hier stehen Zeitpläne der automatischen Aufgaben, z. B. `run_backup_db`
(Datenbank-Backup), `sync_exchange_folders` (Austausch), `auto_scan`
(Speicher-Scan), `send_return_reminders` (Rückgabe-Erinnerungen). Eine Aufgabe
lässt sich dort aus- und einschalten oder ihr Zeitplan ändern.

!!! warnung ""
    Das Backup (`run_backup_db`) nicht ausschalten. Läuft eine Aufgabe nicht,
    meldet das die Benachrichtigung „Hintergrundaufgaben schlagen fehl“.

**Benutzer und Rechte** stehen unter *Nutzer & Projekte*. Nur Konten, die als
Mitarbeitende markiert sind, können die Verwaltung öffnen; was sie dort dürfen,
legen Gruppen und Einzelrechte fest.

**Nicht im Browser einstellbar** (Datei `.env` auf dem Server, Änderung durch
den Server-Betreuer und Neustart):

- welche Module aktiv sind (Ausleihe, Inventar, Austausch, Planung …),
- Domain und HTTPS, Mail-Server und Standardabsender,
- Datenbank, Backup-Ziel, Zugangsdaten zu Diensten des Servers,
- Netzwerkordner, die von Hand eingebunden werden (`/mnt/...`); Freigaben,
  die der Server selbst einbindet, stehen unter
  [Speicherorte](#speicherorte).

### OK-Tools aktualisieren {#update}

Menü *System → Update* (nur Superuser). OK-Tools wird nicht mehr von Hand auf
dem Server aktualisiert: Neue Versionen erscheinen hier, und ein Klick genügt.
Ein Helfer auf dem Server (Update-Agent) fragt jede Minute nach, ob hier etwas
angefordert wurde, und führt es aus.

![Update-Seite mit installierter Version, verfügbarer Version und ihren Änderungen](bilder/e09-update.jpg "System → Update: was neu ist und was das Update kostet.")

**Verfügbar** nennt oben die Version, auf die das Update geht (*Update auf
OK-Tools 4.88.2*), und was es insgesamt kostet; die Knöpfe nennen dieselbe
Version. Zwischenversionen werden nicht einzeln installiert: die neueste
enthält sie. Darunter stehen unter *Änderungen seit …* die Änderungen aller
Versionen seit der installierten, jede mit zwei Zeilen:

- *Unterbrechung*: wie lange die Web-Oberfläche weg ist (meist etwa eine
  Minute) oder *keine*.
- *Datenbank*: *Migration*, wenn das Update die Datenbank ändert, sonst
  *keine Änderung*.

| Knopf | Wirkung |
|---|---|
| Jetzt auf X aktualisieren | Der Server beginnt innerhalb einer Minute. Läuft gerade ein Export, Render oder Download, wartet er bis zu 30 Minuten darauf. |
| Update auf X planen | Datum und Uhrzeit wählen (vorgeschlagen: nächste Nacht 03:30). *Geplantes Update aufheben* nimmt es zurück. |
| Jetzt nach Updates suchen | Der Server schaut sofort nach (sonst stündlich). |
| Zurück auf … | Geht auf die vorher installierte Version zurück, siehe unten. |

Vor jedem Update sichert der Server die Datenbank und die laufende Version.
Danach prüft er, ob die Anmeldeseite antwortet, alle Datenbank-Änderungen
angekommen sind und alle Hintergrund-Worker laufen. Klappt etwas nicht, geht
er **von selbst** auf die alte Version zurück, mit der gesicherten Datenbank,
wenn das Update sie geändert hatte. Unter *Letzter Lauf* steht dann der Grund,
und es kommt die Aufgabe „Update fehlgeschlagen“ (Benachrichtigungen, Modul
System). Diese Version wird danach nicht mehr angeboten.

Angeboten werden nur Versionen, die mit dem Schlüssel des Entwicklers
signiert sind. Eine Version ohne gültige Signatur steht rot da und lässt sich
nicht installieren.

!!! warnung "Zurück auf eine ältere Version"
    Hatte die neuere Version die Datenbank geändert, geht das nur zusammen mit
    der vor dem Update gesicherten Datenbank (Häkchen *auch die Datenbank
    zurückspielen*). Alles, was seit dem Update eingegeben wurde, ist dann
    weg. Lieber den Entwickler fragen, ob eine Korrektur-Version kommt.

Steht oben „Der Update-Agent hat sich noch nie gemeldet“ oder „Keine Meldung
vom Server seit …“, läuft der Helfer auf dem Server nicht. Aufträge von hier
werden dann erst ausgeführt, wenn ihn der Server-Betreuer wieder startet
(`deployment/update/oktools-update.py`, eingerichtet von `update.sh`).

## 14. Häufige Fragen {#fragen}

**Eine Kachel fehlt auf der Konfigurationsseite.**
Das Modul ist auf diesem Server ausgeschaltet, oder dem eigenen Konto fehlt
das Recht dafür.

**Ich sehe den API-Schlüssel nicht mehr. Ist er weg?**
Nein. Steht unter dem Feld „Ein Wert ist gespeichert“, ist er da; er wird nur
nicht angezeigt. Leer speichern behält ihn.

**Die Links in den Genehmigungs-E-Mails führen ins Leere.**
In der Ausleih-Konfiguration stimmt die *Basis-URL der Website* nicht mit der
Adresse des Servers überein.

**Der Etikettendrucker druckt über das Etikett hinaus.**
*Etikettenabstand* auf der Rolle nachmessen und eintragen; bei schiefem Druck
die Versatz-Felder anpassen.

**Benachrichtigungen kommen für Dinge, die wir nicht machen.**
In den Benachrichtigungseinstellungen die Prüfung ausschalten. Einzelne
Einträge lassen sich in der Benachrichtigung selbst mit „nicht mehr melden“
ausblenden.
