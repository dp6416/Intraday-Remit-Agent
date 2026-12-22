"""Factories for the chat model, the guard model and the embedding model, all through the gateway.""" #1
from langchain_openai import ChatOpenAI, OpenAIEmbeddings

from remit_agent import config


def chat_model() -> ChatOpenAI:
    """This is the main model that performs the researchs and writes the answer."""
    return ChatOpenAI(model=config.LLM_MODEL, api_key=config.OPENAI_API_KEY, base_url=config.LLM_API_BASE, temperature=config.TEMPERATURE,
                      timeout=config.LLM_TIMEOUT_S, max_retries=config.LLM_MAX_RETRIES)

def guard_model():
    """Cheap, fast model for input guard"""
    return ChatOpenAI(model=config.GUARD_MODEL, api_key=config.OPENAI_API_KEY, base_url=config.LLM_API_BASE, temperature=config.TEMPERATURE,
                      timeout=config.LLM_TIMEOUT_S, max_retries=config.LLM_MAX_RETRIES)

def embedding_model():
    """Model used for embedding chunks from the corpus"""
    return OpenAIEmbeddings(model=config.EMBED_MODEL, api_key=config.OPENAI_API_KEY, base_url=config.LLM_API_BASE,
                            check_embedding_ctx_length=False,   # send plain text; skips tiktoken, which would download a file at runtime
                            timeout=config.LLM_TIMEOUT_S, max_retries=config.LLM_MAX_RETRIES)

if __name__ == "__main__":
    answer=guard_model().invoke("Hello how are you?") #Test
    print(answer.content)
    embeddings=embedding_model().embed_query("hello I want to know the vector length")
    print(len(embeddings))