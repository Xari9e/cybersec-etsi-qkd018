# Step 4: RFC 8453 (ACTN), l'analogia con le reti classiche

**Obiettivo:** riconoscere in QKD 018 il pattern di controllo gerarchico già standard nelle reti di trasporto. Corrispondenze: orchestrator (MDSC) ↔ controller di dominio (PNC), topologia astratta, provisioning multi-dominio.

| Fonte | Cosa leggere | Link |
|---|---|---|
| IETF RFC 8453, *Framework for Abstraction and Control of TE Networks (ACTN)*, 2018 | §2–4 (concetti, architettura, interfacce CMI/MPI) | [HTML](https://www.rfc-editor.org/rfc/rfc8453.html) · [PDF](https://www.rfc-editor.org/rfc/rfc8453.pdf) |

**Idea per una slide:** tabella di corrispondenza tra ACTN e QKD 018 (MDSC ↔ SDN orchestrator, PNC ↔ SDN controller QKD, MPI ↔ interfaccia QKD 018).

**Confronto con l'orchestrator classico (richiesta del prof):** vedi `bibliografia.md` §2c-bis per le fonti (RFC 8795, RFC 9731, ONF TAPI TR-547, ETSI NFV MANO, ONOS/OpenDaylight/TeraFlowSDN) e la sezione "Confronto con l'orchestrator SDN classico" del paper.
