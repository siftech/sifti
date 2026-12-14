"""The user's menu, and the user's chat speaker."""

import pytest

pytest.importorskip("dash_mantine_components")
pytest.importorskip("dash_iconify")

from sifti import users
from sifti.i18n import use_locale
from sifti.mantine import USER_MENU_TRIGGER, UserMenu, user_speaker
from sifti.users import User, use_user


@pytest.fixture(autouse=True)
def no_process_user():
    users._reset()
    yield
    users._reset()


def pieces(component, kind):
    """Every component of a stand-in type within a tree."""
    found = [component] if type(component).__name__ == kind else []
    children = getattr(component, "children", None)
    if children is None or isinstance(children, str):
        return found
    if not isinstance(children, (list, tuple)):
        children = [children]
    return found + [piece for child in children for piece in pieces(child, kind)]


def dropdown_of(menu):
    """What the menu's dropdown holds, by kind and text."""
    (dropdown,) = pieces(menu, "MenuDropdown")
    return [
        (
            type(entry).__name__,
            entry.children if type(entry).__name__ != "MenuDivider" else None,
        )
        for entry in dropdown.children
    ]


ROSA = User(id="rosa-siftie", name="Rosa Siftie")


def app_items():
    import dash_mantine_components as dmc

    return [dmc.MenuItem("Expand all", id="expand"), dmc.MenuItem("Serialize")]


def test_the_menu_opens_from_the_users_avatar_with_their_name_first():
    menu = UserMenu(app_items(), user=ROSA, profile_href="/user")
    (avatar,) = pieces(menu, "Avatar")
    assert avatar.name == "Rosa Siftie"  # Mantine draws the initials
    assert avatar.variant == "filled"
    (trigger,) = pieces(menu, "ActionIcon")
    assert trigger.className == USER_MENU_TRIGGER
    assert dropdown_of(menu) == [
        ("MenuLabel", "Rosa Siftie"),
        ("MenuItem", "Profile"),
        ("MenuDivider", None),
        ("MenuItem", "Expand all"),
        ("MenuItem", "Serialize"),
    ]
    (profile,) = [
        item for item in pieces(menu, "MenuItem") if item.children == "Profile"
    ]
    assert profile.href == "/user"


def test_with_no_user_the_same_items_open_from_a_plain_icon():
    menu = UserMenu(app_items(), user=None)
    assert pieces(menu, "Avatar") == []
    (icon,) = pieces(menu, "DashIconify")
    assert icon.icon == "tabler:menu-2"
    assert dropdown_of(menu) == [("MenuItem", "Expand all"), ("MenuItem", "Serialize")]


def test_sign_out_comes_last_and_only_with_a_logout_address():
    assert "Sign out" not in str(dropdown_of(UserMenu(app_items(), user=ROSA)))
    users.configure_users(logout_url="/oauth2/sign_out")  # as mount_dash does
    menu = UserMenu(app_items(), user=ROSA)
    assert dropdown_of(menu)[-2:] == [("MenuDivider", None), ("MenuItem", "Sign out")]
    sign_out = pieces(menu, "MenuItem")[-1]
    assert sign_out.href == "/oauth2/sign_out"
    assert sign_out.refresh is True  # a full page load: not a Dash page
    # An address given to the menu wins; None removes Sign out.
    assert pieces(UserMenu(user=ROSA, logout_url="/out"), "MenuItem")[-1].href == "/out"
    assert "Sign out" not in str(
        dropdown_of(UserMenu(app_items(), user=ROSA, logout_url=None))
    )


def test_the_menu_is_the_current_users_by_default():
    assert pieces(UserMenu(app_items()), "Avatar") == []  # nobody: the plain icon
    with use_user(ROSA):
        (avatar,) = pieces(UserMenu(app_items()), "Avatar")
        assert avatar.name == "Rosa Siftie"


def test_a_menu_with_nothing_to_show_is_nothing():
    assert UserMenu(user=None) is None
    assert UserMenu(user=ROSA) is not None  # the name, at least


def test_the_app_styles_the_avatar_and_the_dropdown():
    menu = UserMenu(
        app_items(),
        user=ROSA,
        avatar_color="dark",
        classNames={"dropdown": "my-dark-menu"},
        id="main-menu",
    )
    (avatar,) = pieces(menu, "Avatar")
    assert avatar.color == "dark"
    assert menu.classNames == {"dropdown": "my-dark-menu"}  # reaches dmc.Menu
    assert menu.id == "main-menu" and menu.position == "bottom-end"


def test_the_menus_words_are_translated():
    with use_locale("es"):
        menu = UserMenu(user=ROSA, profile_href="/user", logout_url="/out")
    labels = [item.children for item in pieces(menu, "MenuItem")]
    assert labels == ["Perfil", "Cerrar sesión"]
    (hidden,) = [
        span
        for span in pieces(menu, "Span")
        if span.className == "sifti-visually-hidden"
    ]
    assert hidden.children == "Abrir el menú"  # for screen readers


def test_the_users_speaker_is_on_the_right_with_their_name_and_avatar():
    rosa = User(id="rosa-siftie", name="Rosa Siftie", image="/avatars/rosa.png")
    speaker = user_speaker(rosa, color="#a000aa")
    assert (speaker.name, speaker.image, speaker.align) == (
        "Rosa Siftie",
        "/avatars/rosa.png",
        "right",
    )
    assert speaker.color == "#a000aa"  # the app's color: sifti picks none


def test_with_no_user_the_speaker_is_you():
    assert user_speaker(None).name == "You"
    with use_locale("es"):
        assert user_speaker(None).name == "Tú"
    with use_user(ROSA):
        assert user_speaker().name == "Rosa Siftie"  # the current user by default
