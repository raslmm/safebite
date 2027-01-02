"""Website language (English / European Portuguese): translations and the language switch.

English text is the key, so the code stays readable: ``t("Sign in")`` returns "Iniciar sessão" when
the site is in Portuguese. ``tests/test_pt_version.py`` fails if a string is missing from ``_PT``.
"""

from __future__ import annotations

import re
from typing import Any, Literal, cast

import streamlit as st

DEFAULT_LANGUAGE = "en"
LANGUAGES = {"en": "English", "pt": "Português"}
_COOKIE = "safebite_language"

_PT = {
    # Sign-in, sign-up and landing pages
    "FOOD LABELS, MADE CLEAR": "RÓTULOS ALIMENTARES, SEM COMPLICAÇÕES",
    "Check packaged-food labels against your allergy profile, with clear evidence and results.": (
        "Compare os rótulos dos alimentos embalados com o seu perfil de alergias, com resultados "
        "e evidências claras."
    ),
    "Get started": "Começar",
    "Save your information by logging in, or continue as guest!": (
        "Inicie sessão para guardar as suas informações ou continue como convidado!"
    ),
    "Please enter your details": "Introduza os seus dados",
    "Welcome back": "Boas-vindas!",
    "Sorry, but we don't really do that... :/ Try Google sign-in or contact the app administrator.": (
        "Lamentamos, mas não temos essa opção... :/ Experimente iniciar sessão com o Google ou "
        "contacte o administrador da aplicação."
    ),
    "Email address": "Endereço de e-mail",
    "Password": "Palavra-passe",
    "Confirm password": "Confirmar palavra-passe",
    "Sign in": "Iniciar sessão",
    "Forgot password?": "Esqueceu-se?",
    "or": "ou",
    "Google sign-in is not configured yet.": "O início de sessão com o Google ainda não está configurado.",
    "Sign in with Google": "Iniciar sessão com o Google",
    "Don’t have an account?": "Não tem conta?",
    "Sign up": "Criar conta",
    "Continue as guest": "Continuar como convidado",
    "Create your SafeBite account": "Crie a sua conta SafeBite",
    "Use a password with at least 6 characters.": "Use uma palavra-passe com, pelo menos, 6 caracteres.",
    "Create account": "Criar conta",
    "Don't worry, we won't be asking you to verify email ownership :)": (
        "Não se preocupe, não vamos pedir-lhe para confirmar o e-mail :)"
    ),
    "Back to sign in": "Voltar ao início de sessão",
    "Email or password is incorrect, or sign-in is temporarily locked.": (
        "O e-mail ou a palavra-passe estão incorretos, ou o início de sessão está temporariamente "
        "bloqueado."
    ),
    "The passwords do not match.": "As palavras-passe não coincidem.",
    # Account errors (safebite_agent/email_auth.py)
    "MONGODB_URI is not configured.": "MONGODB_URI não está configurado.",
    "MONGODB_DATABASE is not configured.": "MONGODB_DATABASE não está configurado.",
    "Could not configure the MongoDB account collection.": (
        "Não foi possível configurar a coleção de contas no MongoDB."
    ),
    "Enter a valid email address.": "Introduza um endereço de e-mail válido.",
    "Password must be 128 characters or fewer.": "A palavra-passe não pode ter mais de 128 caracteres.",
    "Could not connect to MongoDB.": "Não foi possível ligar ao MongoDB.",
    "An account may already exist for this email. Try signing in instead.": (
        "Poderá já existir uma conta com este e-mail. Experimente iniciar sessão."
    ),
    "Could not create the account in MongoDB.": "Não foi possível criar a conta no MongoDB.",
    "Could not check the account in MongoDB.": "Não foi possível verificar a conta no MongoDB.",
    "Could not update the account login state.": "Não foi possível atualizar o estado de início de sessão da conta.",
    "Could not load the signed-in account.": "Não foi possível carregar a conta com sessão iniciada.",
    # Navigation and account menu
    "Language": "Idioma",
    "Label checker": "Verificar rótulos",
    "Health tools": "Ferramentas de saúde",
    "Profile overview": "Resumo do perfil",
    "Manage profiles": "Gerir perfis",
    "Scanning history": "Histórico de digitalizações",
    "Guest": "Convidado",
    "Account": "Conta",
    "{count} profile": "{count} perfil",
    "{count} profiles": "{count} perfis",
    "Exit guest session": "Sair da sessão de convidado",
    "Sign out": "Terminar sessão",
    "Check docs/LOGIN_AND_MONGODB.md for login and database setup.": (
        "Consulte docs/LOGIN_AND_MONGODB.md para configurar o início de sessão e a base de dados."
    ),
    # Label scanning
    "Scan a label": "Digitalizar um rótulo",
    "Fill the frame with the ingredient list and hold steady so the text is sharp. "
    "The photo is sent to an AI model to read the label text and is not stored.": (
        "Enquadre a lista de ingredientes e mantenha a câmara estável para que o texto fique "
        "nítido. A fotografia é enviada a um modelo de IA para ler o texto do rótulo e não é "
        "guardada."
    ),
    "Ingredient list": "Lista de ingredientes",
    "English was selected when available; Portuguese is used only when English was not found. "
    "Review the extracted text.": (
        "Foi selecionado o texto em inglês, quando disponível; o português só é usado quando não "
        "há texto em inglês. Reveja o texto extraído."
    ),
    "Use a JPG, JPEG, or PNG photo of the label.": "Use uma fotografia do rótulo em JPG, JPEG ou PNG.",
    "The image is too small to read. Use a larger label photo.": (
        "A imagem é demasiado pequena para ser lida. Use uma fotografia maior do rótulo."
    ),
    "The image dimensions are too large. Upload a smaller photo.": (
        "As dimensões da imagem são demasiado grandes. Carregue uma fotografia mais pequena."
    ),
    "The file is not a readable JPEG or PNG image.": "O ficheiro não é uma imagem JPEG ou PNG legível.",
    "The selected image is empty.": "A imagem selecionada está vazia.",
    "The image is larger than 3 MB. Upload a smaller photo.": (
        "A imagem tem mais de 3 MB. Carregue uma fotografia mais pequena."
    ),
    "Photo scanning needs GOOGLE_API_KEY in app settings.": (
        "A digitalização de fotografias precisa de GOOGLE_API_KEY nas definições da aplicação."
    ),
    "Could not read the label image. Check the model API settings and retry.": (
        "Não foi possível ler a imagem do rótulo. Verifique as definições da API do modelo e tente "
        "novamente."
    ),
    "The image scan returned no text. Try a clearer, closer photo.": (
        "A digitalização não devolveu texto. Experimente uma fotografia mais nítida e próxima."
    ),
    "The scan result could not be read. Try the photo again.": (
        "Não foi possível ler o resultado da digitalização. Tente novamente com a fotografia."
    ),
    # Confirmation dialogs
    "Delete profile?": "Eliminar perfil?",
    "Are you sure you want to delete **{name}**?": "Tem a certeza de que quer eliminar **{name}**?",
    "This can't be undone.": "Esta ação não pode ser anulada.",
    "Yes, delete": "Sim, eliminar",
    "No, keep it": "Não, manter",
    "Save this profile?": "Guardar este perfil?",
    "Are you sure you want to store **{name}** in this guest session?": (
        "Tem a certeza de que quer guardar **{name}** nesta sessão de convidado?"
    ),
    "Are you sure you want to store **{name}** in our database?": (
        "Tem a certeza de que quer guardar **{name}** na nossa base de dados?"
    ),
    "Yes, save profile": "Sim, guardar perfil",
    "No, cancel": "Não, cancelar",
    "Delete saved scan?": "Eliminar digitalização guardada?",
    # Health tools
    "Quick calculators for adults. They give estimates, not medical advice.": (
        "Calculadoras rápidas para adultos. Apresentam estimativas, não aconselhamento médico."
    ),
    "BMI": "IMC",
    "TDEE": "GET",
    "Body mass index from your height and weight. You can save it to your profile.": (
        "Índice de massa corporal a partir da sua altura e peso. Pode guardá-lo no seu perfil."
    ),
    "Total daily energy expenditure: about how many calories you burn in a day.": (
        "Gasto energético total: aproximadamente quantas calorias gasta por dia."
    ),
    "Calculate BMI": "Calcular IMC",
    "Calculate TDEE": "Calcular GET",
    "BMI calculator": "Calculadora de IMC",
    "TDEE calculator": "Calculadora de GET",
    "Height (cm)": "Altura (cm)",
    "Weight (kg)": "Peso (kg)",
    "Underweight": "Baixo peso",
    "Healthy weight": "Peso saudável",
    "Overweight": "Excesso de peso",
    "Obesity": "Obesidade",
    "Your BMI": "O seu IMC",
    "Adult ranges: under 18.5 underweight, 18.5 to 24.9 healthy, 25 to 29.9 overweight, "
    "30 and over obesity. BMI does not account for muscle, age or build.": (
        "Intervalos para adultos: abaixo de 18,5 baixo peso, 18,5 a 24,9 saudável, 25 a 29,9 "
        "excesso de peso, 30 ou mais obesidade. O IMC não tem em conta a massa muscular, a idade "
        "nem a constituição física."
    ),
    "Save BMI for this guest session": "Guardar IMC nesta sessão de convidado",
    "Save BMI to your profile": "Guardar IMC no seu perfil",
    "BMI saved for this guest session.": "IMC guardado nesta sessão de convidado.",
    "BMI saved to your profile.": "IMC guardado no seu perfil.",
    "Last saved: BMI {bmi} ({category}) on {date}.": "Último registo: IMC {bmi} ({category}) em {date}.",
    "Sex": "Sexo",
    "Female": "Feminino",
    "Male": "Masculino",
    "Age": "Idade",
    "Activity level": "Nível de atividade",
    "Sedentary (little or no exercise)": "Sedentário (pouco ou nenhum exercício)",
    "Lightly active (1-3 days a week)": "Ligeiramente ativo (1-3 dias por semana)",
    "Moderately active (3-5 days a week)": "Moderadamente ativo (3-5 dias por semana)",
    "Very active (6-7 days a week)": "Muito ativo (6-7 dias por semana)",
    "Extra active (hard daily exercise or physical job)": (
        "Extremamente ativo (exercício diário intenso ou trabalho físico)"
    ),
    "Your TDEE": "O seu GET",
    "Your BMR": "A sua TMB",
    "{value} kcal/day": "{value} kcal/dia",
    "Calories to maintain your weight": "Calorias para manter o seu peso",
    "Calories burned at complete rest": "Calorias gastas em repouso absoluto",
    "Rough guide: about {lose} kcal/day to lose and {gain} kcal/day to gain around 0.5 kg a week. "
    "Mifflin-St Jeor estimate for adults; talk to a professional for personal advice.": (
        "Referência aproximada: cerca de {lose} kcal/dia para perder e {gain} kcal/dia para ganhar "
        "cerca de 0,5 kg por semana. Estimativa de Mifflin-St Jeor para adultos; consulte um "
        "profissional para aconselhamento personalizado."
    ),
    # Profiles
    "Your profile": "O seu perfil",
    "Profiles": "Perfis",
    "None": "Nenhum",
    "Active profile: **{name}**": "Perfil ativo: **{name}**",
    "Saved scans: **{count}**": "Digitalizações guardadas: **{count}**",
    "Create and maintain a separate allergy profile for each person.": (
        "Crie e mantenha um perfil de alergias separado para cada pessoa."
    ),
    "Active": "Ativo",
    "Profile name": "Nome do perfil",
    "Allergens": "Alergénios",
    "Choose options": "Escolha as opções",
    "Preferred language": "Idioma preferido",
    "Save changes": "Guardar alterações",
    "Use this profile": "Usar este perfil",
    "Delete profile": "Eliminar perfil",
    "Enter a profile name and choose at least one allergen.": (
        "Introduza um nome para o perfil e escolha pelo menos um alergénio."
    ),
    "Profile names must be unique.": "Os nomes dos perfis têm de ser únicos.",
    "Create a profile": "Criar um perfil",
    "Name": "Nome",
    "e.g. My profile": "p. ex., O meu perfil",
    "Create profile": "Criar perfil",
    "Enter a name and choose at least one allergen.": (
        "Introduza um nome e escolha pelo menos um alergénio."
    ),
    # Profile storage errors (safebite_agent/profile_store.py)
    "The login provider did not supply a stable user identity.": (
        "O fornecedor de início de sessão não indicou uma identidade de utilizador estável."
    ),
    "MONGODB_URI is not configured in app secrets.": (
        "MONGODB_URI não está configurado nos segredos da aplicação."
    ),
    "MONGODB_DATABASE is not configured in app secrets.": (
        "MONGODB_DATABASE não está configurado nos segredos da aplicação."
    ),
    "Could not configure the MongoDB connection.": "Não foi possível configurar a ligação ao MongoDB.",
    "Could not connect to MongoDB. Check the URI, database user, and Atlas network access list.": (
        "Não foi possível ligar ao MongoDB. Verifique o URI, o utilizador da base de dados e a "
        "lista de acesso à rede do Atlas."
    ),
    "Could not load the saved allergy profile.": "Não foi possível carregar o perfil de alergias guardado.",
    "The saved allergy profile is invalid. Delete it and create it again.": (
        "O perfil de alergias guardado é inválido. Elimine-o e crie-o novamente."
    ),
    "Could not load the saved allergy profiles.": "Não foi possível carregar os perfis de alergias guardados.",
    "A saved allergy profile is invalid. Edit or remove it before continuing.": (
        "Um perfil de alergias guardado é inválido. Edite-o ou remova-o antes de continuar."
    ),
    "Could not load the active allergy profile.": "Não foi possível carregar o perfil de alergias ativo.",
    "Profile identifiers must be unique and non-empty.": (
        "Os identificadores dos perfis têm de ser únicos e não podem estar vazios."
    ),
    "Profile names must be non-empty and unique.": (
        "Os nomes dos perfis têm de ser únicos e não podem estar vazios."
    ),
    "Preferred language must be English or Portuguese.": "O idioma preferido tem de ser inglês ou português.",
    "The active profile does not exist.": "O perfil ativo não existe.",
    "Could not save the allergy profiles.": "Não foi possível guardar os perfis de alergias.",
    "Could not save the allergy profile.": "Não foi possível guardar o perfil de alergias.",
    "Could not delete the saved allergy profile.": "Não foi possível eliminar o perfil de alergias guardado.",
    "The BMI result is out of range and was not saved.": (
        "O resultado do IMC está fora do intervalo permitido e não foi guardado."
    ),
    "Could not save your BMI to your profile.": "Não foi possível guardar o IMC no seu perfil.",
    "Could not load your saved BMI.": "Não foi possível carregar o IMC guardado.",
    "Could not load your previously scanned goods.": (
        "Não foi possível carregar os produtos digitalizados anteriormente."
    ),
    "A saved product record is invalid.": "Um registo de produto guardado é inválido.",
    "Could not save this scanned good to your profile.": (
        "Não foi possível guardar este produto digitalizado no seu perfil."
    ),
    "Could not remove this scanned good.": "Não foi possível remover este produto digitalizado.",
    # History
    "Saved label text only. Uploaded photos are never saved to history.": (
        "Apenas é guardado o texto dos rótulos. As fotografias carregadas nunca são guardadas no "
        "histórico."
    ),
    "Show full label": "Mostrar rótulo completo",
    "Contains:": "Contém:",
    "May contain:": "Pode conter:",
    "Use this label": "Usar este rótulo",
    "Delete": "Eliminar",
    "No saved scans yet.": "Ainda não há digitalizações guardadas.",
    # Sidebar: active profile and current label
    "Active profile": "Perfil ativo",
    "Choose a profile": "Escolha um perfil",
    "No allergy profiles yet.": "Ainda não há perfis de alergias.",
    "Current label": "Rótulo atual",
    "Scanned product": "Produto digitalizado",
    "saved": "guardado",
    "awaiting review": "a aguardar revisão",
    "Show full label and edit": "Mostrar rótulo completo e editar",
    "Product name": "Nome do produto",
    "Product code": "Código do produto",
    "Label language": "Idioma do rótulo",
    "unknown": "desconhecido",
    "unsupported": "não suportado",
    "Ingredients": "Ingredientes",
    "Contains": "Contém",
    "May contain": "Pode conter",
    "I reviewed the full package label and checked this text.": (
        "Revi o rótulo completo da embalagem e confirmei este texto."
    ),
    "Save reviewed label": "Guardar rótulo revisto",
    "Save to scanning history": "Guardar no histórico",
    "Review the label before saving it to history.": "Reveja o rótulo antes de o guardar no histórico.",
    "No label saved yet. Scan or attach a photo, or enter the label manually.": (
        "Ainda não há nenhum rótulo guardado. Digitalize ou anexe uma fotografia, ou introduza o "
        "rótulo manualmente."
    ),
    "Enter label manually": "Introduzir rótulo manualmente",
    "Enter a label manually": "Introduzir um rótulo manualmente",
    "Review scanned product": "Rever produto digitalizado",
    "Review the extracted text carefully. SafeBite will save this product to your scanning history when you confirm it. You can delete it later from history.": (
        "Reveja cuidadosamente o texto extraído. A SafeBite guardará este produto no seu histórico "
        "quando o confirmar. Pode eliminá-lo mais tarde no histórico."
    ),
    "Rename this item to keep it organised and find it quickly later.": (
        "Altere o nome para manter a organização e o encontrar rapidamente mais tarde."
    ),
    "Save reviewed product": "Guardar produto revisto",
    "Confirm that you reviewed the complete package label first.": (
        "Confirme primeiro que reviu o rótulo completo da embalagem."
    ),
    "Enter the full ingredient list before saving.": (
        "Introduza a lista completa de ingredientes antes de guardar."
    ),
    "Saved {product} to scanning history.": (
        "{product} foi guardado no histórico de digitalizações."
    ),
    "Remove this label from the chat": "Remover este rótulo da conversa",
    "saved label": "rótulo guardado",
    "Some extracted text may be unclear. Review and correct it before use.": (
        "Parte do texto extraído pode não estar clara. Reveja-o e corrija-o antes de o usar."
    ),
    # Chat
    "Check a food label": "Verificar um rótulo",
    "SafeBite is checking": "A SafeBite está a verificar",
    "Choose a profile and add a label, then ask me to check it.": (
        "Escolha um perfil e adicione um rótulo; depois, peça-me para o verificar."
    ),
    "Scan a label with the camera. You can also attach a photo with +.": (
        "Digitalize um rótulo com a câmara. Também pode anexar uma fotografia com +."
    ),
    "Ask SafeBite to check this label": "Peça à SafeBite para verificar este rótulo",
    "Please read this label and tell me what you found.": (
        "Leia este rótulo e diga-me o que encontrou."
    ),
    "I noticed a new allergy. Would you like to add it to the active profile?": (
        "Reparei numa nova alergia. Quer adicioná-la ao perfil ativo?"
    ),
    "Choose an allergy profile and save a label first, then I can check it.": (
        "Escolha primeiro um perfil de alergias e guarde um rótulo; depois, posso verificá-lo."
    ),
    "Add {allergens} to the active profile?": "Adicionar {allergens} ao perfil ativo?",
    "Yes, add": "Sim, adicionar",
    "No, keep unchanged": "Não, manter como está",
    "Confirm deleting the profile **{profile}**?": (
        "Confirma a eliminação do perfil **{profile}**?"
    ),
    "Confirm removing {allergens} from **{profile}**?": (
        "Confirma a remoção de {allergens} do perfil **{profile}**?"
    ),
    "Successfully removed {allergens} from **{profile}**.": (
        "{allergens} removido(s) com sucesso do perfil **{profile}**."
    ),
    "Successfully deleted profile **{profile}**.": (
        "O perfil **{profile}** foi eliminado com sucesso."
    ),
    "Yes, confirm": "Sim, confirmar",
    # Agent and model errors (safebite_agent/agent.py and llm.py)
    "An unexpected model error occurred. Please try again.": (
        "Ocorreu um erro inesperado no modelo. Tente novamente."
    ),
    "The model could not complete this request. Please try again.": (
        "O modelo não conseguiu concluir este pedido. Tente novamente."
    ),
    "The model returned no final answer. Please try again.": (
        "O modelo não devolveu uma resposta final. Tente novamente."
    ),
    "The tool request could not be continued safely.": (
        "Não foi possível continuar o pedido da ferramenta em segurança."
    ),
    "The model returned an invalid tool-call identifier.": (
        "O modelo devolveu um identificador de ferramenta inválido."
    ),
    "The agent reached its tool-call limit before completing the request.": (
        "O assistente atingiu o limite de utilização de ferramentas antes de concluir o pedido."
    ),
    "Google rejected the API key or its access ({status}). Check the key and project.": (
        "A Google rejeitou a chave da API ou o respetivo acesso ({status}). Verifique a chave e o "
        "projeto."
    ),
    "Google rate limit or quota reached. Wait, then try again.": (
        "Foi atingido o limite de pedidos ou a quota da Google. Aguarde e tente novamente."
    ),
    "The configured model was not found or is not available.": (
        "O modelo configurado não foi encontrado ou não está disponível."
    ),
    "Google's service returned {status}. Try again shortly.": (
        "O serviço da Google devolveu o erro {status}. Tente novamente dentro de momentos."
    ),
    "Google rejected the request ({status}). Check its settings.": (
        "A Google rejeitou o pedido ({status}). Verifique as definições."
    ),
    "Could not reach Google. Check the network, then try again.": (
        "Não foi possível contactar a Google. Verifique a ligação à rede e tente novamente."
    ),
    "GOOGLE_API_KEY is missing. Add it to this repo's .env or the Streamlit app's Secrets settings.": (
        "Falta GOOGLE_API_KEY. Adicione-a ao ficheiro .env deste repositório ou aos segredos da "
        "aplicação Streamlit."
    ),
    "Google returned an unexpected streaming response.": "A Google devolveu uma resposta inesperada.",
    # Result card
    "Risk found": "Risco encontrado",
    "Possible risk": "Possível risco",
    "Cannot assess": "Não é possível avaliar",
    "No match found in readable text": "Nenhuma correspondência no texto legível",
    "in the ingredients": "nos ingredientes",
    "in the “Contains” statement": "na declaração «Contém»",
    "in the “May contain” statement": "na declaração «Pode conter»",
    "direct match": "correspondência direta",
    "possible match": "possível correspondência",
    "legal exception review": "exceção legal a rever",
    "threshold unknown": "limiar desconhecido",
    "below threshold": "abaixo do limiar",
    "unresolved extraction": "extração por esclarecer",
    "Annex II": "Anexo II",
    "Always verify against the printed package.": "Confirme sempre na embalagem impressa.",
}


def current_language() -> Literal["en", "pt"]:
    """Return the site language: this session's choice, else the one remembered in the cookie."""
    if st.session_state.get("language") not in LANGUAGES:
        remembered = st.context.cookies.get(_COOKIE)
        st.session_state["language"] = (
            remembered if remembered in LANGUAGES else DEFAULT_LANGUAGE
        )
    return cast(Literal["en", "pt"], str(st.session_state["language"]))


def t(text: str, *, language: str | None = None, **values: Any) -> str:
    """Translate an English UI string, then fill in its ``{placeholders}``.

    Unknown text is returned unchanged.
    """
    if (language or current_language()) == "pt":
        text = _PT.get(text, text)
    return text.format(**values) if values else text


def t_error(message: str) -> str:
    """Translate a user-safe error message, including the ones that carry an HTTP status."""
    status = re.search(r"\b[1-5]\d\d\b", message)
    if status and message not in _PT:
        template = message.replace(status.group(), "{status}", 1)
        if template in _PT:
            return t(template, status=status.group())
    return t(message)


def format_number(value: float, decimals: int = 0) -> str:
    """Format a number for the site language: 1,234.5 in English, 1 234,5 in Portuguese."""
    text = f"{value:,.{decimals}f}"
    if current_language() == "pt":
        text = text.replace(",", "\u00a0").replace(".", ",")
    return text


def _pick_language() -> None:
    st.session_state["language"] = st.session_state["language_picker"]


def language_switch() -> None:
    """Draw the EN / PT switch and remember the choice in a cookie.

    The cookie holds only "en" or "pt". It is needed because a page reload, and the redirect to
    Google sign-in, both start a new Streamlit session.
    """
    language = current_language()
    st.session_state["language_picker"] = language
    st.segmented_control(
        t("Language"),
        list(LANGUAGES),
        format_func=str.upper,
        required=True,
        key="language_picker",
        on_change=_pick_language,
        label_visibility="collapsed",
    )
    # `language` is always a key of LANGUAGES, so no user input reaches this script.
    st.html(
        '<div class="sb-language-script"></div><script>'
        f'document.cookie = "{_COOKIE}={language}; path=/; max-age=31536000; samesite=lax";'
        f'document.documentElement.lang = "{"pt-PT" if language == "pt" else "en"}";</script>',
        unsafe_allow_javascript=True,
    )
