"""Interface translations: English source text to European Portuguese (pt-PT).

Streamlit has no built-in translation support, so the app looks up its own text here.
The English text is the key; text without a translation is shown unchanged.
"""

import re
from typing import Literal

Language = Literal["en", "pt"]

LANGUAGE_NAMES: dict[Language, str] = {"en": "English", "pt": "Português"}

_PT: dict[str, str] = {
    # Sign-in pages
    "Language": "Idioma",
    "FOOD LABELS, MADE CLEAR": "RÓTULOS ALIMENTARES, SEM DÚVIDAS",
    "Check packaged-food labels against your allergy profile, with clear evidence and results.": (
        "Compare os rótulos de alimentos embalados com o seu perfil de alergias, "
        "com resultados e evidências claros."
    ),
    "Get started": "Começar",
    "Save your information by logging in, or continue as guest!": (
        "Inicie sessão para guardar os seus dados ou continue como convidado!"
    ),
    "Please enter your details": "Introduza os seus dados",
    "Welcome back": "Olá de novo",
    "Sorry, but we don't really do that... :/ Try Google sign-in or contact the app administrator.": (
        "Lamentamos, mas não é possível recuperar a palavra-passe. "
        "Experimente iniciar sessão com o Google ou contacte o administrador da aplicação."
    ),
    "Email address": "Endereço de e-mail",
    "Password": "Palavra-passe",
    "Confirm password": "Confirmar palavra-passe",
    "Sign in": "Iniciar sessão",
    "Forgot password?": "Esqueceu-se da palavra-passe?",
    "or": "ou",
    "Google sign-in is not configured yet.": (
        "O início de sessão com o Google ainda não está configurado."
    ),
    "Sign in with Google": "Iniciar sessão com o Google",
    "Don’t have an account?": "Não tem conta?",
    "Sign up": "Criar conta",
    "Continue as guest": "Continuar como convidado",
    "Create your SafeBite account": "Crie a sua conta SafeBite",
    "Use a password with at least 6 characters.": (
        "Utilize uma palavra-passe com, pelo menos, 6 caracteres."
    ),
    "Create account": "Criar conta",
    "Don't worry, we won't be asking you to verify email ownership :)": (
        "Não se preocupe, não vamos pedir-lhe que confirme o seu e-mail :)"
    ),
    "Back to sign in": "Voltar ao início de sessão",
    "Email or password is incorrect, or sign-in is temporarily locked.": (
        "O e-mail ou a palavra-passe estão incorretos, ou o início de sessão está "
        "temporariamente bloqueado."
    ),
    "The passwords do not match.": "As palavras-passe não coincidem.",
    # Sidebar: account and profile
    "Food-label screening": "Análise de rótulos alimentares",
    "Guest": "Convidado",
    "guest": "convidado",
    "email": "e-mail",
    "google": "Google",
    "signed in": "sessão iniciada",
    "Exit guest session": "Sair da sessão de convidado",
    "Sign out": "Terminar sessão",
    "Your profile": "O seu perfil",
    "Select the allergens you want to check": "Selecione os alergénios que pretende verificar",
    "Choose one or more": "Escolha um ou mais",
    "Preferred language": "Idioma preferido",
    "Guest mode: your allergy selections and label stay in this session only. "
    "They are not saved to an account or MongoDB.": (
        "Modo de convidado: as alergias selecionadas e o rótulo ficam apenas nesta sessão. "
        "Não são guardados numa conta nem no MongoDB."
    ),
    "I agree to save my allergy selections to my account for future sessions.": (
        "Autorizo que as alergias selecionadas sejam guardadas na minha conta para sessões futuras."
    ),
    "Allergy information is sensitive health data. Save only if you want this feature.": (
        "A informação sobre alergias é um dado de saúde sensível. "
        "Guarde-a apenas se pretender esta funcionalidade."
    ),
    "Save profile": "Guardar perfil",
    "Agree to profile storage before saving.": "Autorize o armazenamento do perfil antes de guardar.",
    "Choose at least one allergen before saving.": (
        "Escolha, pelo menos, um alergénio antes de guardar."
    ),
    "Allergy profile saved to your account.": "Perfil de alergias guardado na sua conta.",
    "Delete saved profile": "Eliminar perfil guardado",
    "This permanently removes your saved allergy selections from the database.": (
        "Esta ação remove definitivamente da base de dados as alergias que guardou."
    ),
    "I understand this cannot be undone.": "Compreendo que esta ação não pode ser anulada.",
    "Delete my saved profile": "Eliminar o meu perfil guardado",
    "Saved profile deleted.": "Perfil guardado eliminado.",
    # Sidebar: scanning
    "Scan a product": "Digitalizar um produto",
    "Capture the ingredient panel or upload a clear label photo. "
    "Check the extracted text before saving it.": (
        "Fotografe a lista de ingredientes ou carregue uma fotografia nítida do rótulo. "
        "Verifique o texto extraído antes de o guardar."
    ),
    "Image source": "Origem da imagem",
    "Upload photo": "Carregar fotografia",
    "Use camera": "Utilizar câmara",
    "Upload label image": "Carregar imagem do rótulo",
    "Take label photo": "Fotografar o rótulo",
    "Reading the label…": "A ler o rótulo…",
    "English text was selected when available; Portuguese is used when no English "
    "version was found. Review the fields below carefully.": (
        "Foi selecionado o texto em inglês, quando disponível; o português é utilizado quando não "
        "existe versão em inglês. Reveja cuidadosamente os campos abaixo."
    ),
    "No English or Portuguese ingredient list was found. SafeBite cannot assess "
    "this image; enter a supported version manually.": (
        "Não foi encontrada uma lista de ingredientes em inglês ou português. A SafeBite não "
        "consegue avaliar esta imagem; introduza manualmente uma versão num destes idiomas."
    ),
    # Sidebar: label details
    "Label details": "Dados do rótulo",
    "Review the recognized text, or enter it manually, before saving the label.": (
        "Reveja o texto reconhecido, ou introduza-o manualmente, antes de guardar o rótulo."
    ),
    "Product name": "Nome do produto",
    "Optional": "Opcional",
    "Printed product code (optional)": "Código do produto impresso (opcional)",
    "e.g. G-03535": "p. ex., G-03535",
    "Label language": "Idioma do rótulo",
    "English": "Inglês",
    "Portuguese": "Português",
    "Unknown": "Desconhecido",
    "Other language": "Outro idioma",
    "Ingredients": "Ingredientes",
    "e.g. wheat flour, milk powder, salt": "p. ex., farinha de trigo, leite em pó, sal",
    "Contains / may contain statements": "Menções «contém» / «pode conter»",
    "Contains": "Contém",
    "e.g. milk": "p. ex., leite",
    "May contain": "Pode conter",
    "e.g. peanuts": "p. ex., amendoins",
    "I reviewed the full package label and checked this text.": (
        "Revi o rótulo completo da embalagem e verifiquei este texto."
    ),
    "Save reviewed label": "Guardar rótulo revisto",
    "The scan flagged text that may be unclear. Correct it above before saving.": (
        "A digitalização assinalou texto que pode não estar legível. Corrija-o acima antes de guardar."
    ),
    "Review the full package label and confirm it before saving.": (
        "Reveja o rótulo completo da embalagem e confirme-o antes de guardar."
    ),
    "Enter the full ingredient list before saving the label.": (
        "Introduza a lista completa de ingredientes antes de guardar o rótulo."
    ),
    "Reviewed label saved for this session.": "Rótulo revisto guardado para esta sessão.",
    # Sidebar: history
    "I agree to save this product and reviewed label text to my account.": (
        "Autorizo que este produto e o texto revisto do rótulo sejam guardados na minha conta."
    ),
    "The uploaded image is not saved. Only the product details and reviewed label text are stored.": (
        "A imagem carregada não é guardada. São guardados apenas os dados do produto e o texto "
        "revisto do rótulo."
    ),
    "Guest scan history is kept only for this session.": (
        "O histórico de digitalizações do convidado é mantido apenas durante esta sessão."
    ),
    "Save to previously scanned goods": "Guardar nos produtos digitalizados",
    "Check the consent box before saving product history.": (
        "Assinale a caixa de autorização antes de guardar o histórico de produtos."
    ),
    "Scanned product": "Produto digitalizado",
    "Product saved to your scan history.": "Produto guardado no seu histórico de digitalizações.",
    "Label photos are sent to the configured Google model for text extraction and are not stored. "
    "Product history is saved only after you opt in and save it.": (
        "As fotografias dos rótulos são enviadas para o modelo da Google configurado, para extração "
        "do texto, e não são guardadas. O histórico de produtos só é guardado com a sua autorização."
    ),
    "Clear session": "Limpar sessão",
    "Previously scanned goods": "Produtos digitalizados anteriormente",
    "Choose a saved product…": "Escolha um produto guardado…",
    "Saved product": "Produto guardado",
    "Confirm removal of the selected scan.": "Confirmar a remoção da digitalização selecionada.",
    "Remove selected saved good": "Remover o produto selecionado",
    "Previously scanned goods will appear here when saved.": (
        "Os produtos digitalizados aparecerão aqui depois de guardados."
    ),
    "Removed the saved scan.": "A digitalização guardada foi removida.",
    # Main page
    "Check a food label": "Verificar um rótulo alimentar",
    "Ask a question about the label you saved. The assessment comes from the deterministic checker.": (
        "Faça uma pergunta sobre o rótulo que guardou. A avaliação é feita pelo verificador "
        "determinístico."
    ),
    "Active profile": "Perfil ativo",
    "No allergens selected yet.": "Ainda não selecionou alergénios.",
    "Current label": "Rótulo atual",
    "Saved · {label_language} · ingredient text ready": "Guardado · {label_language} · texto dos ingredientes pronto",
    "No label saved yet.": "Ainda não guardou nenhum rótulo.",
    "Ask SafeBite to check this label": "Peça à SafeBite para verificar este rótulo",
    "Checking the label…": "A verificar o rótulo…",
    "Check docs/LOGIN_AND_MONGODB.md for login and database setup.": (
        "Consulte docs/LOGIN_AND_MONGODB.md para configurar o início de sessão e a base de dados."
    ),
    # Results
    "Risk found": "Risco encontrado",
    "Possible risk": "Risco possível",
    "No match found in readable text": "Nenhuma correspondência encontrada no texto legível",
    "Cannot assess": "Não é possível avaliar",
    "direct match": "correspondência direta",
    "possible match": "correspondência possível",
    "legal exception review": "exceção legal a rever",
    "threshold unknown": "limite desconhecido",
    "below threshold": "abaixo do limite",
    "unresolved extraction": "extração por esclarecer",
    "Annex II": "Anexo II",
    # Checker explanations. The checker answers in the label's language; the interface
    # shows them in the user's language, so these pairs must match allergen_checker.py.
    "Select at least one allergen before checking a label.": (
        "Selecione pelo menos um alergénio antes de analisar o rótulo."
    ),
    "This label language is not supported.": "O idioma deste rótulo não é suportado.",
    "The label language could not be identified.": "Não foi possível identificar o idioma do rótulo.",
    "The ingredient text is missing or incomplete; the label cannot be assessed.": (
        "O texto dos ingredientes está em falta ou incompleto; não é possível avaliar o rótulo."
    ),
    "Review the uncertain extracted text before checking the label.": (
        "Reveja o texto extraído assinalado como incerto antes de analisar o rótulo."
    ),
    "Review the uncertain extracted text before relying on this assessment.": (
        "Reveja o texto extraído assinalado como incerto antes de utilizar esta avaliação."
    ),
    "The label text is incomplete, so the whole label cannot be assessed.": (
        "O texto do rótulo está incompleto, por isso não é possível avaliar o rótulo completo."
    ),
    "A selected allergen matched readable ingredient or contains text. "
    "Review the evidence and any listed exceptions.": (
        "Foi encontrado um alergénio selecionado nos ingredientes ou na declaração «contém». "
        "Reveja a evidência e as exceções indicadas."
    ),
    "A possible allergen match or unresolved condition needs your attention.": (
        "Existe uma possível correspondência ou condição por esclarecer que requer atenção."
    ),
    "No selected allergen matched the readable text. This is not a safety guarantee.": (
        "Não foi encontrado um alergénio selecionado no texto legível. "
        "Isto não garante que o produto seja seguro."
    ),
    # Chat
    "Choose your allergens and add a label, then ask me to check it.": (
        "Escolha os seus alergénios, adicione um rótulo e peça-me para o verificar."
    ),
    "Hi, I’m SafeBite. Choose your allergens and add a label in the sidebar, "
    "then ask me to check it. I’ll show the checker’s result and supporting text here.": (
        "Olá, sou a SafeBite. Escolha os seus alergénios e adicione um rótulo na barra lateral e, "
        "em seguida, peça-me para o verificar. Mostrarei aqui o resultado e o texto que o sustenta."
    ),
    "Your chat and label session have been cleared. Add a label when you are ready.": (
        "A conversa e o rótulo desta sessão foram limpos. Adicione um rótulo quando quiser."
    ),
    "Choose at least one allergen and save the complete label text in the sidebar first.": (
        "Primeiro, escolha pelo menos um alergénio e guarde o texto completo do rótulo na barra lateral."
    ),
    "I noticed you mentioned an allergy to {names}. Would you like me to add "
    "that to your active allergy profile? I’ll wait for your confirmation.": (
        "Reparei que mencionou uma alergia a: {names}. Quer que a adicione ao seu perfil de "
        "alergias ativo? Fico a aguardar a sua confirmação."
    ),
    "Add {names} to your allergy profile?": "Adicionar ao seu perfil de alergias: {names}?",
    "SafeBite only changes your profile after you confirm here. "
    "Your account is updated only if you already opted in to profile storage.": (
        "A SafeBite só altera o seu perfil depois de confirmar aqui. A sua conta só é atualizada "
        "se já tiver autorizado o armazenamento do perfil."
    ),
    "Add to profile": "Adicionar ao perfil",
    "Keep unchanged": "Manter sem alterações",
    "Added to your active allergy selection for this guest session.": (
        "Adicionada às alergias selecionadas nesta sessão de convidado."
    ),
    "Allergy added and saved to your account.": "Alergia adicionada e guardada na sua conta.",
    "Added to the active selection, but the account save failed: {error}": (
        "Adicionada à seleção ativa, mas não foi possível guardar na conta: {error}"
    ),
    "Added to your active selection. Agree to profile storage and choose Save profile "
    "in the sidebar to keep this change for future sessions.": (
        "Adicionada à sua seleção ativa. Para manter esta alteração em sessões futuras, autorize o "
        "armazenamento do perfil e escolha Guardar perfil na barra lateral."
    ),
    # Quick replies: these pairs must match agent.py.
    "Hi! I’m SafeBite. I can check food labels against your selected allergens.": (
        "Olá! Sou a SafeBite. Posso verificar rótulos de alimentos com base nos "
        "alergénios selecionados."
    ),
    "I’m doing well, thanks! Ready to help check a food label.": (
        "Estou bem, obrigada! Pronta para ajudar a verificar um rótulo."
    ),
    "I can check a food label against your selected allergens and show the evidence.": (
        "Posso verificar um rótulo com base nos alergénios selecionados e mostrar as evidências."
    ),
    # Agent and model errors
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
        "Não foi possível continuar o pedido em segurança."
    ),
    "The model returned an invalid tool-call identifier.": (
        "O modelo devolveu um identificador de ferramenta inválido."
    ),
    "The agent reached its tool-call limit before completing the request.": (
        "O assistente atingiu o limite de chamadas a ferramentas antes de concluir o pedido."
    ),
    "GOOGLE_API_KEY is missing. Add it to this repo's .env or the Streamlit app's Secrets settings.": (
        "Falta a GOOGLE_API_KEY. Adicione-a ao ficheiro .env deste repositório ou aos Secrets da "
        "aplicação Streamlit."
    ),
    "Google rate limit or quota reached. Wait, then try again.": (
        "Foi atingido o limite de pedidos ou a quota da Google. Aguarde e tente novamente."
    ),
    "The configured model was not found or is not available.": (
        "O modelo configurado não foi encontrado ou não está disponível."
    ),
    "Could not reach Google. Check the network, then try again.": (
        "Não foi possível contactar a Google. Verifique a ligação à rede e tente novamente."
    ),
    "Google returned an unexpected streaming response.": "A Google devolveu uma resposta inesperada.",
    # Photo errors
    "Use a JPG, JPEG, or PNG photo of the label.": (
        "Utilize uma fotografia do rótulo em formato JPG, JPEG ou PNG."
    ),
    "The image is too small to read. Use a larger label photo.": (
        "A imagem é demasiado pequena para ser lida. Utilize uma fotografia maior do rótulo."
    ),
    "The image dimensions are too large. Upload a smaller photo.": (
        "As dimensões da imagem são demasiado grandes. Carregue uma fotografia mais pequena."
    ),
    "The file is not a readable JPEG or PNG image.": (
        "O ficheiro não é uma imagem JPEG ou PNG legível."
    ),
    "The selected image is empty.": "A imagem selecionada está vazia.",
    "The image is larger than 10 MB. Upload a smaller photo.": (
        "A imagem tem mais de 10 MB. Carregue uma fotografia mais pequena."
    ),
    "Photo scanning needs GOOGLE_API_KEY in app settings.": (
        "A digitalização de fotografias requer a GOOGLE_API_KEY nas definições da aplicação."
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
    # Account and storage errors
    "MONGODB_URI is not configured.": "A MONGODB_URI não está configurada.",
    "MONGODB_DATABASE is not configured.": "A MONGODB_DATABASE não está configurada.",
    "Could not configure the MongoDB account collection.": (
        "Não foi possível configurar a coleção de contas no MongoDB."
    ),
    "Enter a valid email address.": "Introduza um endereço de e-mail válido.",
    "Password must be 128 characters or fewer.": (
        "A palavra-passe não pode ter mais de 128 caracteres."
    ),
    "Could not connect to MongoDB.": "Não foi possível ligar ao MongoDB.",
    "An account may already exist for this email. Try signing in instead.": (
        "Pode já existir uma conta com este e-mail. Experimente iniciar sessão."
    ),
    "Could not create the account in MongoDB.": "Não foi possível criar a conta no MongoDB.",
    "Could not check the account in MongoDB.": "Não foi possível verificar a conta no MongoDB.",
    "Could not update the account login state.": (
        "Não foi possível atualizar o estado de início de sessão da conta."
    ),
    "Could not load the signed-in account.": "Não foi possível carregar a conta com sessão iniciada.",
    "The login provider did not supply a stable user identity.": (
        "O fornecedor de início de sessão não indicou uma identidade de utilizador estável."
    ),
    "MONGODB_URI is not configured in app secrets.": (
        "A MONGODB_URI não está configurada nos segredos da aplicação."
    ),
    "MONGODB_DATABASE is not configured in app secrets.": (
        "A MONGODB_DATABASE não está configurada nos segredos da aplicação."
    ),
    "Could not configure the MongoDB connection.": "Não foi possível configurar a ligação ao MongoDB.",
    "Could not connect to MongoDB. Check the URI, database user, and Atlas network access list.": (
        "Não foi possível ligar ao MongoDB. Verifique o URI, o utilizador da base de dados e a lista "
        "de acesso à rede do Atlas."
    ),
    "Could not load the saved allergy profile.": (
        "Não foi possível carregar o perfil de alergias guardado."
    ),
    "The saved allergy profile is invalid. Delete it and create it again.": (
        "O perfil de alergias guardado é inválido. Elimine-o e crie-o novamente."
    ),
    "Preferred language must be English or Portuguese.": (
        "O idioma preferido tem de ser inglês ou português."
    ),
    "Could not save the allergy profile.": "Não foi possível guardar o perfil de alergias.",
    "Could not delete the saved allergy profile.": (
        "Não foi possível eliminar o perfil de alergias guardado."
    ),
    "Could not load your previously scanned goods.": (
        "Não foi possível carregar os produtos digitalizados anteriormente."
    ),
    "A saved product record is invalid.": "O registo de um produto guardado é inválido.",
    "Could not save this scanned good to your profile.": (
        "Não foi possível guardar este produto no seu perfil."
    ),
    "Could not remove this scanned good.": "Não foi possível remover este produto.",
}

# Fixed app text that may already be in Portuguese, such as checker explanations for a
# Portuguese label, must also be shown in English when that is the interface language.
_EN: dict[str, str] = {portuguese: english for english, portuguese in _PT.items()}

# Messages that include a status code.
_PT_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(
            r"Google rejected the API key or its access \((\d+)\)\. Check the key and project\."
        ),
        r"A Google rejeitou a chave de API ou o respetivo acesso (\1). Verifique a chave e o projeto.",
    ),
    (
        re.compile(r"Google's service returned (\d+)\. Try again shortly\."),
        r"O serviço da Google devolveu o erro \1. Tente novamente dentro de momentos.",
    ),
    (
        re.compile(r"Google rejected the request \((\d+)\)\. Check its settings\."),
        r"A Google rejeitou o pedido (\1). Verifique as definições.",
    ),
)


def translate(text: str, language: Language, **values: str) -> str:
    """Return fixed app text in the given language, filling in any named values.

    Only exact matches are translated, so user text and model answers pass through unchanged.
    """
    if language == "pt":
        result = _PT.get(text, text)
        if result == text:
            for pattern, replacement in _PT_PATTERNS:
                if match := pattern.fullmatch(text):
                    result = match.expand(replacement)
                    break
    else:
        result = _EN.get(text, text)
    return result.format(**values) if values else result


def language_from_locale(locale: str | None) -> Language:
    """Choose the starting language from the browser locale."""
    return "pt" if (locale or "").lower().startswith("pt") else "en"
