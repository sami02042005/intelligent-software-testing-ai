"""Utilitaires partagés par les scénarios Selenium."""
from __future__ import annotations

import uuid

from selenium.webdriver.remote.webdriver import WebDriver

PASSWORD = "Secret123"


def unique_email(prefix: str = "user") -> str:
    return f"{prefix}.{uuid.uuid4().hex[:10]}@example.com"


def submit_post_with_csrf(driver: WebDriver, url: str) -> None:
    """Soumet un POST depuis le navigateur avec le jeton CSRF de la page courante."""
    token = driver.find_element("css selector", "input[name='csrf_token']").get_attribute("value")
    driver.execute_script(
        """
        const form = document.createElement('form');
        form.method = 'POST';
        form.action = arguments[0];
        const input = document.createElement('input');
        input.type = 'hidden';
        input.name = 'csrf_token';
        input.value = arguments[1];
        form.appendChild(input);
        document.body.appendChild(form);
        form.submit();
        """,
        url,
        token,
    )
