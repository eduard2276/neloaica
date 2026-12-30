"""English and Romanian text for the application screens.

English is the default and the lookup key. ``tr("Add document")`` returns that
same text while the language is English, and the Romanian text while it is
Romanian. A missing Romanian entry falls back to the English key.

The choice is applied once, at startup. Screens build their labels in
``setup_ui`` and do not rebuild them when the stored language changes.
"""

LANGUAGE_EN = "en"
LANGUAGE_RO = "ro"

_language = LANGUAGE_EN

# Keyed by the exact English string passed to tr().
ROMANIAN = {
    "Clients": "Clienți",
    "Cars": "Mașini",
    "Labor": "Manoperă",
    "Parts": "Piese",
    "Defects": "Defecte",
    "Employees": "Angajați",
    "Receipts": "Devize",
    "Receipts List": "Listă de devize",
    "Settings": "Setări",
    "👥 Clients": "👥 Clienți",
    "🚗 Cars": "🚗 Mașini",
    "⚙️ Labor Services": "⚙️ Servicii manoperă",
    "🔧 Parts": "🔧 Piese",
    "⚠️ Defects": "⚠️ Defecte",
    "🧑‍💼 Employees": "🧑‍💼 Angajați",
    "🧾 Receipts": "🧾 Devize",
    "🧾 New Receipt": "🧾 Deviz nou",
    "Application Settings": "Setări aplicație",
    "Language:": "Limbă:",
    "TVA (%):": "TVA (%):",
    "Receipt Number:": "Număr deviz:",
    "e.g. 21.00": "ex. 21.00",
    "e.g. 1": "ex. 1",
    "Edit": "Editează",
    "Save": "Salvează",
    "Cancel": "Anulează",
    "Database Backup": "Copie de rezervă",
    "Create a backup of your database to protect your data.": (
        "Creează o copie de rezervă a bazei de date pentru a-ți proteja datele."
    ),
    "💾 Create Backup Now": "💾 Creează o copie acum",
    "Updates": "Actualizări",
    "Current version: {version}": "Versiune curentă: {version}",
    "Click the button to check for updates.": "Apasă butonul pentru a căuta actualizări.",
    "🔄 Check for Updates": "🔄 Caută actualizări",
    "Validation Error": "Eroare de validare",
    "TVA must be between 0 and 100.": "TVA trebuie să fie între 0 și 100.",
    "Receipt number must be at least 1.": "Numărul devizului trebuie să fie cel puțin 1.",
    "Settings Saved": "Setări salvate",
    "Settings have been saved successfully!": "Setările au fost salvate.",
    "Settings have been saved. Restart the application to use the new language.": (
        "Setările au fost salvate. Repornește aplicația pentru a folosi noua limbă."
    ),
    "Backup Created": "Copie creată",
    "Database backup created successfully!\n\nLocation:\n{path}": (
        "Copia de rezervă a fost creată.\n\nLocație:\n{path}"
    ),
    "Backup Failed": "Crearea copiei a eșuat",
    "Failed to create database backup. Please try again.": (
        "Nu s-a putut crea copia de rezervă. Încearcă din nou."
    ),
    "Checking for updates...": "Se caută actualizări...",
    "You are on the latest version ({version}).": "Ai cea mai recentă versiune ({version}).",
    "Version {version} is available (current: {current}).": (
        "Versiunea {version} este disponibilă (curentă: {current})."
    ),
    "Update check failed. See details in the dialog.": (
        "Verificarea actualizărilor a eșuat. Vezi detaliile în fereastră."
    ),
    "Could not check for updates:\n\n{message}\n\nCheck your internet connection and try again.": (
        "Nu s-au putut verifica actualizările:\n\n{message}\n\n"
        "Verifică conexiunea la internet și încearcă din nou."
    ),
    "Update Available": "Actualizare disponibilă",
    "Version {version} is available.\nCurrent version: {current}.\n\n"
    "Download and install it now? The app will restart at the end.": (
        "Versiunea {version} este disponibilă.\nVersiune curentă: {current}.\n\n"
        "Descarci și instalezi acum? Aplicația se va reporni la final."
    ),
    "[Mandatory update]": "[Actualizare obligatorie]",
    "Version {version} is available but was not downloaded.": (
        "Versiunea {version} este disponibilă, dar nu a fost descărcată."
    ),
    "Download failed.": "Descărcarea a eșuat.",
    "Update download failed:\n\n{error}": "Descărcarea actualizării a eșuat:\n\n{error}",
    "Download was cancelled.": "Descărcarea a fost anulată.",
    "Download finished without a result.": "Descărcarea s-a încheiat fără rezultat.",
    "Install Update?": "Instalezi actualizarea?",
    "Version {version} has been downloaded.\n\n"
    "The app needs to close to install it. "
    "It will restart automatically at the end. Continue?": (
        "Versiunea {version} a fost descărcată.\n\n"
        "Aplicația trebuie închisă pentru instalare. "
        "Se va reporni automat la final. Continui?"
    ),
    "Update {version} is staged at {path}. Click again to install it.": (
        "Actualizarea {version} este pregătită la {path}. Apasă din nou pentru a o instala."
    ),
    "Install failed.": "Instalarea a eșuat.",
    "Update install failed:\n\n{error}": "Instalarea actualizării a eșuat:\n\n{error}",
    "Closing the application to finalise the install...": (
        "Se închide aplicația pentru a finaliza instalarea..."
    ),
    "Downloading Neloaica v{version}": "Se descarcă Neloaica v{version}",
    "Downloading version {version}...": "Se descarcă versiunea {version}...",
    "Downloading version {version}... {percent}% ({done} / {total})": (
        "Se descarcă versiunea {version}... {percent}% ({done} / {total})"
    ),
    "Downloading version {version}... {done}": "Se descarcă versiunea {version}... {done}",
    "Waiting for the verified ZIP in {folder}.": "Se așteaptă arhiva verificată în {folder}.",
    "Downloading the update in your browser...": "Se descarcă actualizarea în browser...",
    "Preparing Neloaica v{version}": "Se pregătește Neloaica v{version}",
    "Preparing version {version}... {percent}% ({done} / {total})": (
        "Se pregătește versiunea {version}... {percent}% ({done} / {total})"
    ),
    "Copying and verifying {file}...": "Se copiază și se verifică {file}...",
    "📦 Install Update from ZIP...": "📦 Instalează actualizarea din ZIP...",
    "Choose an update ZIP you downloaded yourself from the Neloaica releases page.": (
        "Alege un ZIP de actualizare descărcat de tine de pe pagina de versiuni Neloaica."
    ),
    "You can also download the ZIP yourself and install it with "
    '"Install Update from ZIP...".': (
        "Poți descărca singur arhiva ZIP și o poți instala cu "
        "„Instalează actualizarea din ZIP...”."
    ),
    "Choose the update ZIP": "Alege arhiva ZIP de actualizare",
    "Update archive (*.zip)": "Arhivă de actualizare (*.zip)",
    "The update file was not accepted.": "Fișierul de actualizare nu a fost acceptat.",
    "The update file could not be prepared.": "Fișierul de actualizare nu a putut fi pregătit.",
    "The update file could not be prepared:\n\n{error}": (
        "Fișierul de actualizare nu a putut fi pregătit:\n\n{error}"
    ),
    "Installation was cancelled.": "Instalarea a fost anulată.",
    "The file does not exist:\n{path}": "Fișierul nu există:\n{path}",
    'The version could not be read from the file name "{name}".\n\n'
    "Keep the original name from the releases page, "
    "for example Neloaica-v1.2.3-windows.zip.": (
        "Versiunea nu a putut fi citită din numele fișierului „{name}”.\n\n"
        "Păstrează numele original de pe pagina de versiuni, "
        "de exemplu Neloaica-v1.2.3-windows.zip."
    ),
    "This file is not newer than the installed version ({version}).\n\n"
    "Choose a more recent update.": (
        "Acest fișier nu este mai nou decât versiunea instalată ({version}).\n\n"
        "Alege o actualizare mai recentă."
    ),
    '"{name}" is not a valid ZIP archive.': "„{name}” nu este o arhivă ZIP validă.",
    '"{name}" does not look like a Neloaica release '
    "(Neloaica.exe is missing, or the folders are not laid out as expected).": (
        "„{name}” nu pare o versiune Neloaica (lipsește Neloaica.exe sau folderele "
        "nu sunt organizate cum trebuie)."
    ),
    '"{name}" is password protected or contains files outside the install folder, '
    "so it was not accepted.": (
        "„{name}” este protejat cu parolă sau conține fișiere în afara folderului de "
        "instalare, deci nu a fost acceptat."
    ),
    "Install version {version} from\n{filename}\n\nSHA-256: {sha256}\n\n": (
        "Instalezi versiunea {version} din\n{filename}\n\nSHA-256: {sha256}\n\n"
    ),
    "The file matches the published release.": "Fișierul corespunde versiunii publicate.",
    "Its authenticity could not be checked against the published release. "
    "Continue only if you downloaded it yourself from the official "
    "Neloaica releases page.": (
        "Autenticitatea nu a putut fi verificată față de versiunea publicată. "
        "Continuă doar dacă l-ai descărcat chiar tu de pe pagina oficială "
        "de versiuni Neloaica."
    ),
    "The app needs to close to install it. "
    "It will restart automatically at the end. Continue?": (
        "Aplicația trebuie să se închidă pentru instalare. "
        "Se va reporni automat la final. Continui?"
    ),
    "Cancelling download...": "Se anulează descărcarea...",
    "OK": "OK",
    "Yes": "Da",
    "No": "Nu",
    "Add document": "Adaugă document",
    "Document name": "Nume document",
    "Name:": "Nume:",
    "Name": "Nume",
    "File": "Fișier",
    "Add": "Adaugă",
    "Edit document": "Editează document",
    "Choose another file": "Alege alt fișier",
    "Vehicle documents": "Documente vehicul",
    "Documents · {plate}": "Documente · {plate}",
    "Client documents": "Documente client",
    "Documents · {name}": "Documente · {name}",
    "This client has no documents yet.": "Acest client nu are încă documente.",
    "Added": "Adăugat",
    "Open": "Deschide",
    "Save a copy": "Salvează o copie",
    "Delete": "Șterge",
    "Use the actions column to open, edit, save a copy or delete.": (
        "Folosește coloana de acțiuni pentru a deschide, edita, salva o copie sau șterge."
    ),
    "This vehicle has no documents yet.": "Acest vehicul nu are încă documente.",
    "Invalid document": "Document invalid",
    "Error": "Eroare",
    "The document could not be attached.": "Documentul nu a putut fi atașat.",
    "Document unavailable": "Document indisponibil",
    "The document is no longer available.": "Documentul nu mai este disponibil.",
    "The changes could not be saved.": "Modificările nu au putut fi salvate.",
    "Confirm deletion": "Confirmă ștergerea",
    'Delete the document "{name}"?': "Ștergi documentul „{name}”?",
    "The document could not be deleted.": "Documentul nu a putut fi șters.",
    "Preview unavailable": "Previzualizare indisponibilă",
    "The PDF cannot be opened.": "PDF-ul nu poate fi deschis.",
    "The image cannot be opened.": "Imaginea nu poate fi deschisă.",
    "The file could not be saved.": "Fișierul nu a putut fi salvat.",
    "Choose a document": "Alege un document",
    "Documents (*.pdf *.jpg *.jpeg *.png)": "Documente (*.pdf *.jpg *.jpeg *.png)",
    "Documents": "Documente",
    "Documents:": "Documente:",
    "These documents could not be attached: {names}": (
        "Aceste documente nu au putut fi atașate: {names}"
    ),
    "Enter a name for the document.": "Introdu un nume pentru document.",
    "Choose a PDF, JPG, or PNG file.": "Alege un fișier PDF, JPG sau PNG.",
    "The file exceeds the 10 MB limit.": "Fișierul depășește limita de 10 MB.",
    "The file contents do not match the selected format.": (
        "Conținutul fișierului nu corespunde formatului selectat."
    ),
    "The PDF is damaged or cannot be opened.": "PDF-ul este deteriorat sau nu poate fi deschis.",
    "The image is damaged or cannot be read.": "Imaginea este deteriorată sau nu poate fi citită.",
    "Add Car": "Adaugă mașină",
    "Edit Car": "Editează mașina",
    "Client:": "Client:",
    "-- Select Client --": "-- Selectează clientul --",
    "Plate Number:": "Număr înmatriculare:",
    "Enter plate number (e.g., ABC-1234)": "Introdu numărul (ex. ABC-1234)",
    "VIN:": "VIN:",
    "Enter VIN (17 characters)": "Introdu VIN-ul (17 caractere)",
    "Model:": "Model:",
    "Enter model (e.g., Audi A4)": "Introdu modelul (ex. Audi A4)",
    "Kilometers:": "Kilometri:",
    "e.g. 120 000": "ex. 120 000",
    "Please select a client.": "Selectează un client.",
    "Plate number is required.": "Numărul de înmatriculare este obligatoriu.",
    "Plate number must contain at least one dash (e.g., ABC-1234).": (
        "Numărul trebuie să conțină cel puțin o cratimă (ex. ABC-1234)."
    ),
    "Plate number cannot contain only numbers. It must include letters.": (
        "Numărul nu poate conține doar cifre. Trebuie să includă litere."
    ),
    "VIN is required.": "VIN-ul este obligatoriu.",
    "VIN must be exactly 17 characters.": "VIN-ul trebuie să aibă exact 17 caractere.",
    "Model is required.": "Modelul este obligatoriu.",
    "Kilometers is required.": "Kilometrii sunt obligatorii.",
    "Kilometers must be a positive number.": "Kilometrii trebuie să fie un număr pozitiv.",
    "Search cars by plate, VIN, model or client...": (
        "Caută mașini după număr, VIN, model sau client..."
    ),
    "➕ Add Car": "➕ Adaugă mașină",
    "ID": "ID",
    "Client": "Client",
    "Plate Number": "Număr înmatriculare",
    "VIN": "VIN",
    "Model": "Model",
    "Kilometers": "Kilometri",
    "Actions": "Acțiuni",
    "km": "km",
    "Lei": "Lei",
    "0.00 Lei": "0.00 Lei",
    "A car with this VIN already exists.": "Există deja o mașină cu acest VIN.",
    "No Selection": "Nicio selecție",
    "Please select a car to edit.": "Selectează o mașină pentru editare.",
    "Failed to add car: {error}": "Nu s-a putut adăuga mașina: {error}",
    "Failed to update car: {error}": "Nu s-a putut actualiza mașina: {error}",
    "Please select a car to delete.": "Selectează o mașină pentru ștergere.",
    "Confirm Delete": "Confirmă ștergerea",
    "Are you sure you want to delete {model} ({plate})?": "Sigur ștergi {model} ({plate})?",
    "Add Client": "Adaugă client",
    "Edit Client": "Editează clientul",
    "First Name:": "Prenume:",
    "Enter first name": "Introdu prenumele",
    "Last Name:": "Nume:",
    "Enter last name": "Introdu numele",
    "Address:": "Adresă:",
    "Enter address": "Introdu adresa",
    "First name is required.": "Prenumele este obligatoriu.",
    "Last name is required.": "Numele este obligatoriu.",
    "Address is required.": "Adresa este obligatorie.",
    "Search clients by name...": "Caută clienți după nume...",
    "➕ Add Client": "➕ Adaugă client",
    "First Name": "Prenume",
    "Last Name": "Nume",
    "Address": "Adresă",
    "Please select a client to edit.": "Selectează un client pentru editare.",
    "Please select a client to delete.": "Selectează un client pentru ștergere.",
    "Are you sure you want to delete {name}?": "Sigur ștergi {name}?",
    "Add Part": "Adaugă piesă",
    "Edit Part": "Editează piesa",
    "Part Name:": "Piesă:",
    "Enter part name": "Introdu numele piesei",
    "Part name is required.": "Numele piesei este obligatoriu.",
    "Search parts...": "Caută piese...",
    "➕ Add Part": "➕ Adaugă piesă",
    "Part Name": "Piesă",
    "Duplicate Entry": "Intrare duplicată",
    "A part named '{name}' already exists.": "Există deja o piesă numită „{name}”.",
    "Please select a part to edit.": "Selectează o piesă pentru editare.",
    "Please select a part to delete.": "Selectează o piesă pentru ștergere.",
    "Are you sure you want to delete the part '{name}'?": "Sigur ștergi piesa „{name}”?",
    "Add Service": "Adaugă serviciu",
    "Edit Service": "Editează serviciul",
    "Service Name:": "Serviciu:",
    "Enter service name": "Introdu numele serviciului",
    "Service name is required.": "Numele serviciului este obligatoriu.",
    "Search services...": "Caută servicii...",
    "➕ Add Service": "➕ Adaugă serviciu",
    "Service Name": "Serviciu",
    "A service named '{name}' already exists.": "Există deja un serviciu numit „{name}”.",
    "Please select a service to edit.": "Selectează un serviciu pentru editare.",
    "Please select a service to delete.": "Selectează un serviciu pentru ștergere.",
    "Are you sure you want to delete the service '{name}'?": "Sigur ștergi serviciul „{name}”?",
    "Add Defect": "Adaugă defect",
    "Edit Defect": "Editează defectul",
    "Defect:": "Defect:",
    "Enter defect description": "Introdu descrierea defectului",
    "Defect description is required.": "Descrierea defectului este obligatorie.",
    "Search defects...": "Caută defecte...",
    "➕ Add Defect": "➕ Adaugă defect",
    "Defect": "Defect",
    "A defect named '{name}' already exists.": "Există deja un defect numit „{name}”.",
    "Please select a defect to edit.": "Selectează un defect pentru editare.",
    "Please select a defect to delete.": "Selectează un defect pentru ștergere.",
    "Are you sure you want to delete the defect '{name}'?": "Sigur ștergi defectul „{name}”?",
    "Add Employee": "Adaugă angajat",
    "Edit Employee": "Editează angajatul",
    "Search employees by name...": "Caută angajați după nume...",
    "➕ Add Employee": "➕ Adaugă angajat",
    "An employee named '{name}' already exists.": "Există deja un angajat numit „{name}”.",
    "Please select an employee to edit.": "Selectează un angajat pentru editare.",
    "Add New Part": "Adaugă piesă nouă",
    "Part:": "Piesă:",
    "Select a part": "Selectează o piesă",
    "Add new part to database": "Adaugă o piesă nouă în bază",
    "Success": "Succes",
    "Part '{name}' has been added to the database.": "Piesa „{name}” a fost adăugată în bază.",
    "Failed to add part: {error}": "Nu s-a putut adăuga piesa: {error}",
    "Parts received from client": "Piese primite de la client",
    "Add a new part to the database": "Adaugă o piesă nouă în bază",
    "Total Parts Cost:": "Cost total piese:",
    "-- Select Part --": "-- Selectează piesa --",
    "Units:": "Bucăți:",
    "Price/Unit:": "Preț/bucată:",
    "e.g. 150 Lei": "ex. 150 Lei",
    "Part '{name}' added successfully!": "Piesa „{name}” a fost adăugată.",
    "Parts Used": "Piese folosite",
    "Add New Labor Service": "Adaugă serviciu de manoperă",
    "Service:": "Serviciu:",
    "Add a new labor service to the database": "Adaugă un serviciu de manoperă în bază",
    "Total Labor Cost:": "Cost total manoperă:",
    "e.g. 1 500.00 Lei": "ex. 1 500.00 Lei",
    "-- Select Labor Service --": "-- Selectează serviciul --",
    "Labor service '{name}' added successfully!": "Serviciul „{name}” a fost adăugat.",
    "Failed to add labor service: {error}": "Nu s-a putut adăuga serviciul: {error}",
    "Labor Services": "Servicii manoperă",
    "Estimates": "Estimări",
    "Estimate Cost:": "Cost estimat:",
    "Pick estimated final date": "Alege data estimată de finalizare",
    "Estimated Final Date:": "Data estimată de finalizare:",
    "Select Estimated Final Date": "Selectează data estimată de finalizare",
    "Add New Defect": "Adaugă defect nou",
    "Add new defect to database": "Adaugă un defect nou în bază",
    "Select a defect": "Selectează un defect",
    "Defect '{name}' added successfully!": "Defectul „{name}” a fost adăugat.",
    "Failed to add defect: {error}": "Nu s-a putut adăuga defectul: {error}",
    "Defects by the Client": "Defecte semnalate de client",
    "Discovered Defects": "Defecte descoperite",
    "Search receipts by client name...": "Caută devize după numele clientului...",
    "➕ New Receipt": "➕ Deviz nou",
    "🔽 Filters": "🔽 Filtre",
    "Sort:": "Sortare:",
    "Date: Newest first": "Dată: cele mai noi",
    "Date: Oldest first": "Dată: cele mai vechi",
    "Grand Total: High to low": "Total: mare la mic",
    "Grand Total: Low to high": "Total: mic la mare",
    "Client: A to Z": "Client: A la Z",
    "Client: Z to A": "Client: Z la A",
    "Car": "Mașină",
    "Car:": "Mașină:",
    "Date": "Dată",
    "Grand Total": "Total",
    "Status": "Stare",
    "Edit receipt": "Editează devizul",
    "Delete receipt": "Șterge devizul",
    "Filtering by status: {status}": "Filtrare după stare: {status}",
    "All": "Toate",
    "Ongoing": "În lucru",
    "Done": "Finalizat",
    "Unsaved Changes": "Modificări nesalvate",
    "This receipt has unsaved changes.\nAre you sure you want to close it?": (
        "Acest deviz are modificări nesalvate.\nSigur îl închizi?"
    ),
    "Are you sure you want to delete receipt #{receipt_id} for {client}?": (
        "Sigur ștergi devizul #{receipt_id} pentru {client}?"
    ),
    "Unknown": "Necunoscut",
    "Filter Receipts": "Filtrează devizele",
    "Status:": "Stare:",
    "Clear Filters": "Șterge filtrele",
    "Apply": "Aplică",
    "Total (Labor + Parts):": "Total (manoperă + piese):",
    "🔄 Reset Form": "🔄 Resetează formularul",
    "💾 Save Receipt": "💾 Salvează devizul",
    "📄 Generate & Finish": "📄 Generează și finalizează",
    "Text size:": "Mărime text:",
    "Decrease text size (Ctrl+-)": "Micșorează textul (Ctrl+-)",
    "Increase text size (Ctrl++)": "Mărește textul (Ctrl++)",
    "Reset": "Resetează",
    "Reset text size (Ctrl+0)": "Resetează mărimea textului (Ctrl+0)",
    "Receipt not found.": "Devizul nu a fost găsit.",
    "Edit Receipt #{receipt_id}": "Editează devizul #{receipt_id}",
    "Missing Information": "Informații lipsă",
    "Please select a client before saving the receipt.": (
        "Selectează un client înainte de a salva devizul."
    ),
    "Duplicate Receipt": "Deviz duplicat",
    "A receipt for plate '{plate}' on {date} already exists (Receipt #{receipt_id}).": (
        "Există deja un deviz pentru numărul „{plate}” din {date} (Deviz #{receipt_id})."
    ),
    "Saved": "Salvat",
    "Receipt #{receipt_id} has been updated.": "Devizul #{receipt_id} a fost actualizat.",
    "Receipt #{receipt_id} has been created.": "Devizul #{receipt_id} a fost creat.",
    "All fields have been cleared.": "Toate câmpurile au fost golite.",
    "Receipt #{receipt_id}": "Deviz #{receipt_id}",
    "New Receipt": "Deviz nou",
    "Receipt #{receipt_id} - {client}": "Deviz #{receipt_id} - {client}",
    "Failed to generate receipt:\n{details}": "Nu s-a putut genera devizul:\n{details}",
    "Template Not Found": "Șablonul nu a fost găsit",
    "The Excel template was not found.\n\nPlease reinstall the application or contact support.": (
        "Șablonul Excel nu a fost găsit.\n\nReinstalează aplicația sau contactează suportul."
    ),
    "Please select a client before generating the receipt.": (
        "Selectează un client înainte de a genera devizul."
    ),
    "Receipt Generated": "Deviz generat",
    "Receipt has been generated successfully!\n\nFile saved to:\n{path}": (
        "Devizul a fost generat.\n\nFișier salvat la:\n{path}"
    ),
    "Receipt Information": "Informații deviz",
    "Select a client": "Selectează un client",
    "Select a car": "Selectează o mașină",
    "Plate number": "Număr înmatriculare",
    "Pick a date": "Alege data",
    "Executant:": "Executant:",
    "Select an executant": "Selectează executantul",
    "Date:": "Dată:",
    "Select Date": "Selectează data",
    "Could not start the update check: {error}": (
        "Nu s-a putut porni verificarea actualizărilor: {error}"
    ),
    "Unexpected error: {error}": "Eroare neașteptată: {error}",
}


def set_language(language: str) -> None:
    """Use ``en`` or ``ro`` for later ``tr`` calls. Anything else stays English."""
    global _language
    _language = language if language in (LANGUAGE_EN, LANGUAGE_RO) else LANGUAGE_EN


def current_language() -> str:
    """Return the language currently used by ``tr``."""
    return _language


def tr(text: str) -> str:
    """Return ``text`` in the active language.

    Placeholders stay in the English key, for example
    ``tr("Current version: {version}").format(version="1.0")``.
    """
    if _language == LANGUAGE_RO:
        return ROMANIAN.get(text, text)
    return text
