---
title: Facturatie met een minimum en een maximum per order
module: wesmea_invoice_thresholds
documented_version: 20.0.2.2.5
summary: Een order pas vanaf een minimumbedrag voorstellen voor facturatie, en reageren als er te veel openstaat
keywords: drempel, minimum, maximum, te factureren, openstaand bedrag, voorschot, blokkeren, vrijgeven, tijdregistratie vergrendelen, uren boeken, conceptfactuur, waarschuwing
sequence: 54
---
## Wat doet facturatie met drempel

Per verkooporder kan je twee grenzen instellen, allebei **zonder btw**:

- **Minimum:** de order komt pas bij "Te factureren" als het bedrag hoger is dan het minimum. Zo vermijd je kleine facturen.
- **Maximum:** staat er te veel open bij de klant, dan komt er een activiteit, een waarschuwing of een slot op nieuwe uren.

Alleen een verkoopmanager wijzigt deze instellingen. Anderen zien ze wel.

## Hoe werkt het minimum te factureren

- Vergeleken wordt: wat te factureren is, min de geboekte voorschotten die nog niet verrekend zijn.
- Het bedrag moet **hoger** zijn dan het minimum. Gelijk is niet genoeg.
- Onder het minimum staat de factuurstatus op "Niets te factureren" en toont de order een gele melding met het wachtende bedrag.
- Het minimum blokkeert niets: met de hand factureren kan altijd.
- Is het bedrag negatief, bijvoorbeeld door een retour, dan blijft de order te factureren.

## Hoe werkt het maximaal openstaand bedrag

Het **Openstaand bedrag** is de som van:

- het onbetaalde deel van geboekte facturen;
- werk dat nog niet gefactureerd is;
- conceptfacturen, behalve een concept van een voorschot;
- min de openstaande voorschotten.

Een factuur "in betaling" telt als betaald. Het maximum is bereikt zodra het openstaande bedrag **gelijk is aan of hoger** dan het maximum.

Odoo herrekent dit bij een wijziging van de order of de orderregels, bij het boeken van uren, bij een betaling en bij het verwijderen van een conceptfactuur. Daarnaast is er een dagelijkse controle.

## Wat gebeurt er bij het bereiken van het maximum

| Keuze bij "Bij bereiken van het maximum" | Gevolg |
|---|---|
| Activiteit | een activiteit voor de verkoper, of anders de teamleider |
| Waarschuwing | alleen de rode melding op de order |
| Tijdregistratie vergrendelen | rode melding, en gebruikers kunnen geen **nieuwe** uren meer op de order boeken |

Bij een slot:

- Bestaande uren blijven bewerkbaar, ook het aantal uren.
- Bestaande uren van een andere order **verplaatsen** naar de vergrendelde order wordt geweigerd.
- Een import van uren en automatische processen van Odoo worden **niet** tegengehouden. Er kunnen dus toch uren bijkomen.

Met **Conceptfactuur maken** maakt Odoo daarnaast één conceptfactuur van alles wat te factureren is. Dat gebeurt op de achtergrond, kort nadat het maximum bereikt is, en dus niet op het moment zelf. Je controleert en bevestigt die factuur zelf.

## Eerst lezen in de database: minimum en maximum

| Wat | Velden op `sale.order` |
|---|---|
| Minimum | `wesmea_threshold_active`, `wesmea_threshold_min`, `wesmea_threshold_warning`, `wesmea_open_advance_amount` |
| Maximum | `wesmea_threshold_max`, `wesmea_max_applies`, `wesmea_max_exposure`, `wesmea_max_reached`, `wesmea_max_warning` |
| Reactie | `wesmea_max_action` (activity, warning, lock), `wesmea_max_mode` (auto, blocked, released), `wesmea_max_reason` |
| Conceptfactuur | `wesmea_max_invoice`, `wesmea_max_invoice_pending` |
| Status | `invoice_status`, `state`, `invoicing_closed` |

Het offertesjabloon (`sale.order.template`) heeft dezelfde velden voor minimum, maximum, reactie en conceptfactuur.

## Stappen: minimum en maximum op een order instellen

1. Open de order en ga naar het tabblad **Overige info**.
2. Zet **Facturatie met drempel** aan.
3. Vul **Minimum te factureren** in.
4. Vul zo nodig **Maximaal openstaand bedrag** in. 0 is geen maximum. Het maximum moet minstens zo hoog zijn als het minimum.
5. Kies **Bij bereiken van het maximum** en eventueel **Conceptfactuur maken**.

**Met impact:** is het maximum al bereikt, dan volgt de reactie meteen. Bij een slot kunnen collega's geen uren meer boeken.

## Stappen: standaardwaarden via het offertesjabloon

1. Open het offertesjabloon en vul dezelfde velden in bij de facturatie.
2. Nieuwe offertes met dit sjabloon nemen de waarden over.

Een sjabloon wijzigen verandert **geen** bestaande orders. Kies je op een order een ander sjabloon, dan worden de waarden van die order wel overschreven.

## Stappen: een order blokkeren of vrijgeven

1. Kies als verkoopmanager bij **Controle maximum**:
   - **Automatisch:** Odoo vergelijkt de bedragen;
   - **Geblokkeerd:** het maximum geldt als bereikt, ook zonder maximumbedrag;
   - **Vrijgegeven:** het maximum geldt nooit als bereikt.
2. Vul bij Geblokkeerd en Vrijgegeven een **Reden** in.

**Met impact:** Geblokkeerd en Vrijgegeven blijven gelden tot iemand ze wijzigt, of tot **Facturatie met drempel** uitgezet wordt. Dan gaat de controle terug naar Automatisch en verdwijnt de reden. Een geblokkeerde order krijgt geen automatische conceptfactuur.

## Stappen: een order weer onder het maximum krijgen

- Laat openstaande facturen betalen en registreer de betaling, of
- maak een voorschotfactuur en registreer de betaling ervan.

De rode melding vermeldt hoeveel er minstens betaald moet worden, inclusief btw. Alleen een voorschot opmaken is niet genoeg: het moet betaald zijn.

## Wat kan niet met minimum en maximum

- Een maximum gebruiken als `wesmea_max_applies` onwaar is. Een andere module kan orders uitsluiten; de velden zijn dan verborgen.
- Een grens instellen voor meerdere orders of voor een klant samen.
- Automatisch een creditnota maken.
- Een verwijderde automatische conceptfactuur terugkrijgen: ze komt pas opnieuw als het maximum later nog eens bereikt wordt.

## Foutmeldingen bij minimum en maximum

| Melding | Oorzaak en oplossing |
|---|---|
| Op … kan geen nieuwe tijd geboekt worden: het maximumbedrag is bereikt of de order is geblokkeerd. … | Vraag een verkoopmanager. Oplossing: betaling, hoger maximum of vrijgeven. |
| Enkel een verkoopmanager kan de instellingen van de facturatiedrempel wijzigen. | Je hebt niet het recht. Vraag een verkoopmanager. |
| Geef een reden op om de order te blokkeren of vrij te geven. | Vul **Reden** in. |
| Het maximum moet leeg zijn, of groter dan 0 en minstens het minimum. | Verhoog het maximum of verlaag het minimum. |
| De factuur van … voor het bereikte maximum kon niet gemaakt worden: er zijn nog conceptfacturen. … | Bevestig of verwijder de bestaande conceptfacturen. |
| Er is niets meer te factureren: volg de betaling van de openstaande facturen op. | Alles is gefactureerd. Alleen betaling helpt nog. |
| Er is geen factuur gemaakt voor het bereikte maximum: de openstaande voorschotten zijn groter dan wat te factureren is. | Er is meer vooruitbetaald dan gepresteerd. Controleer de voorschotten. |

## Waarom staat een order niet bij Te factureren

1. Lees `wesmea_threshold_warning`: staat er een wachtend bedrag, dan is het minimum niet gehaald.
2. Is er een openstaand voorschot? Dat gaat van het bedrag af.
3. Is de order bevestigd en niet gesloten voor facturatie?
4. Is er iets geleverd of gepresteerd? Dit hangt af van het factuurbeleid van de regel.

## Testplan voor minimum en maximum

1. Maak op de testomgeving een order met een dienst op basis van uren, een minimum en een maximum.
2. Boek uren onder het minimum en daarna erboven, en controleer telkens de factuurstatus.
3. Kies het slot, boek uren tot het maximum bereikt is en probeer nog een uur te boeken.
4. Factureer, registreer de betaling en controleer dat boeken weer kan.
