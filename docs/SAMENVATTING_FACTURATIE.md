# Facturatie in één oogopslag

Fish Architecten · stand 26 december 2026 · wordt nog getest · bedragen excl. btw, tenzij anders vermeld

## Welke regels gelden voor mijn order?

```
Heeft de order producten met facturatie per milestone?
│
├─ JA, en niet uitgeschakeld ──► A. Per milestone  +  B. Voorschotten
│                                (geen maximum)
│
└─ NEE, of uitgeschakeld ──────► C. Minimum  +  D. Maximum
                                 (beide optioneel)
```

Staan er op een order per milestone ook andere lijnen? Dan geldt voor die lijnen ook **C. Minimum**.

## A. Per milestone

```
uren boeken ──► milestone bereikt ──► order "Te factureren" ──► u maakt de factuur
```

| ⚪ Grijs | 🔴 Rood | 🟡 Geel | 🟢 Groen |
|---|---|---|---|
| niet bereikt | te factureren | wacht op betaling of verrekening | afgehandeld |

Voorbeeld op de verkooporder:

![Labels per milestone](milestone_labels.png)

## B. Voorschotten

```
Factuur maken + volgend voorschot
   ├─► factuur: uren van de bereikte milestone
   └─► voorschotfactuur: volgende milestone (standaard 50%, aanpasbaar)
```

**Verrekening**, alleen met uren van dezelfde milestone:

| Factuur met uren is ... | Voorschot | Wat doet u? |
|---|---|---|
| minstens even groot | volledig verrekend | niets |
| kleiner, er komen nog uren | niet verrekend, u krijgt een taak | later verrekenen |
| kleiner, er komen geen uren meer | niet verrekend, melding op de factuur | crediteren via de link |
| negatief op een btw-tarief | verrekend, met melding | behouden of apart crediteren |

## C. Minimum

| Te factureren, min open voorschotten | In "Te factureren"? |
|---|---|
| meer dan het minimum | ja |
| minimum of minder | nee (zelf factureren kan altijd) |

## D. Maximum

```
onbetaalde facturen + conceptfacturen + nog te factureren werk − open voorschotten
                              │
                       ≥ maximum?  ──► rode melding + uw gekozen actie
                              │
                     betalen (facturen of voorschot)
                              │
                       < maximum   ──► blokkering vervalt vanzelf
```

| Actie (kies er één) | Taak voor verantwoordelijke | Teken bij de taak | Tijd boeken |
|---|:---:|:---:|:---:|
| Activiteit | ✔ | | ✔ |
| Waarschuwing | | ⚠ | ✔ |
| Tijdregistratie vergrendelen | | ⛔ | ✖ |

| Extra | Werking |
|---|---|
| Conceptfactuur maken | concept van alles wat te factureren is; u bevestigt zelf |
| Geblokkeerd | handmatig altijd "bereikt", met reden |
| Vrijgegeven | handmatig nooit "bereikt", met reden |

## Wie doet wat?

| | Verkoopmanager | Anderen |
|---|:---:|:---:|
| Minimum, maximum, milestone-facturatie instellen | ✔ | alleen bekijken |

Minimum en maximum kunnen vooraf op een **offertesjabloon** staan.

## Let op

| Situatie | Gevolg |
|---|---|
| Taak te factureren per milestone, maar geen milestone toegekend | niet gefactureerd; taak is gemarkeerd |
| Milestone bereikt zonder te factureren uren | voorschot zelf crediteren vanop de voorschotfactuur |
| Meerdere orders van één klant | elke order een eigen factuur |
