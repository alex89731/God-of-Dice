from discord.ext import commands
import discord
import random
import re


class InitiativeState:
    SUITS = ('♣', '♦', '♥', '♠')
    RANKS = ['2', '3', '4', '5', '6', '7', '8', '9', '10', 'J', 'Q', 'K', 'A']
    JOKER = 'Joker'

    # Русские названия для таблицы
    TRAIT_NAMES = {
        'q': 'стремительность',
        'l': 'хладнокровие',
        'i': 'хладнокровие+',
        'h': 'медлительность'
    }

    def __init__(self):
        self.deck = []
        self.discard = []
        self.current_round = {}
        self.on_hold = set()
        self.joker_this_round = False
        self.round_number = 0

    def full_deck(self):
        return [f"{r}{s}" for s in self.SUITS for r in self.RANKS] + [self.JOKER] * 2

    def shuffle_deck(self):
        full = self.deck + self.discard
        random.shuffle(full)
        self.deck = full
        self.discard = []

    def ensure_cards(self, needed=1):
        if len(self.deck) < needed:
            self.shuffle_deck()

    def draw_card(self):
        self.ensure_cards(1)
        card = self.deck.pop()
        self.discard.append(card)
        if card == self.JOKER:
            self.joker_this_round = True
        return card

    def card_value(self, card):
        if card == self.JOKER:
            return (100, 100)
        rank = card[:-1]
        return (self.RANKS.index(rank), self.SUITS.index(card[-1]))

    @staticmethod
    def format_card(card):
        return "JOKER" if card == InitiativeState.JOKER else card

    @staticmethod
    def format_all_cards(cards):
        if not cards:
            return ""
        # Убираем лишние символы для таблицы
        return "[" + ", ".join(InitiativeState.format_card(c) for c in cards) + "]"

    def get_trait_display(self, traits):
        active = []
        if traits.get('q'): active.append(self.TRAIT_NAMES['q'])
        if traits.get('i'):
            active.append(self.TRAIT_NAMES['i'])
        elif traits.get('l'):
            active.append(self.TRAIT_NAMES['l'])
        if traits.get('h'): active.append(self.TRAIT_NAMES['h'])
        return ",".join(active) if active else "-"

    @staticmethod
    def parse_name_and_traits(token):
        name = token
        traits = {'q': False, 'l': False, 'i': False, 'h': False}

        while True:
            changed = False
            for flag, key in [('-q', 'q'), ('-l', 'l'), ('-i', 'i'), ('-h', 'h')]:
                if name.lower().endswith(flag):
                    traits[key] = True
                    name = name[:-len(flag)]
                    changed = True
            if not changed:
                break
        return name.strip(), traits


class Initiative(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.states = {}

    def get_state(self, ctx):
        gid = ctx.guild.id if ctx.guild else ctx.channel.id
        if gid not in self.states:
            self.states[gid] = InitiativeState()
        return self.states[gid]

    async def _show_initiative(self, ctx, state):
        if not state.current_round:
            await ctx.send("Инициатива пуста. Используйте `!f` для старта.")
            return

        sorted_chars = sorted(
            state.current_round.items(),
            key=lambda x: state.card_value(x[1]['card']),
            reverse=True
        )

        # Формируем таблицу в блоке кода
        header = f"Раунд {state.round_number}  |  Осталось карт: {len(state.deck)}"
        lines = [header, "-" * len(header)]

        # Заголовки колонок
        # Имя (20), Черты (20), Карта (10), Остальное
        lines.append(f"{'Имя':<20} {'Черты':<20} {'Карта':<10} Все карты")

        for name, data in sorted_chars:
            hold = " (Hold)" if name in state.on_hold else ""
            traits_d = state.get_trait_display(data['traits'])
            card_s = state.format_card(data['card'])
            # Исправлено: теперь показываем список карт всегда, даже если там 1 карта
            all_s = state.format_all_cards(data['all_cards'])

            # Обрезаем имя если оно слишком длинное, чтобы не ломать таблицу
            disp_name = (name[:18] + '..') if len(name) > 20 else name

            lines.append(f"{disp_name:<20} {traits_d:<20} {card_s:<10} {all_s}{hold}")

        await ctx.send("```\n" + "\n".join(lines) + "\n```")

    def _deal_to_character(self, state, name, traits):
        all_cards = []
        num_draws = 1
        if traits.get('i'):
            num_draws = 3
        elif traits.get('l'):
            num_draws = 2

        for _ in range(num_draws):
            all_cards.append(state.draw_card())

        if traits.get('h'):
            if num_draws == 1: all_cards.append(state.draw_card())
            jokers = [c for c in all_cards if c == state.JOKER]
            non_jokers = [c for c in all_cards if c != state.JOKER]
            if jokers:
                best_card = state.JOKER
            else:
                best_card = min(non_jokers, key=state.card_value)
        else:
            best_card = state.JOKER if state.JOKER in all_cards else max(all_cards, key=state.card_value)

        if traits.get('q') and best_card != state.JOKER:
            current_rank_idx = state.card_value(best_card)[0]
            while current_rank_idx <= 3:
                extra = state.draw_card()
                all_cards.append(extra)
                if state.card_value(extra) > state.card_value(best_card):
                    best_card = extra
                if extra == state.JOKER: break
                current_rank_idx = state.card_value(extra)[0]

        state.current_round[name] = {
            'card': best_card,
            'all_cards': all_cards,
            'traits': traits.copy()
        }

    @commands.command(name='f', aliases=['fight'])
    async def start_fight(self, ctx):
        state = self.get_state(ctx)
        state.deck = state.full_deck()
        random.shuffle(state.deck)
        state.discard = []
        state.current_round = {}
        state.on_hold = set()
        state.joker_this_round = False
        state.round_number = 1
        await ctx.send(f"⚔️ **Бой начат!** Колода перетасована. Раунд 1.")

    @commands.command(name='di', aliases=['deal'])
    async def deal_cards(self, ctx, *, names: str):
        state = self.get_state(ctx)
        if not names.strip():
            await ctx.send("Укажите имена персонажей.")
            return

        tokens = names.split()
        dealt_names = []
        for token in tokens:
            name, traits = InitiativeState.parse_name_and_traits(token)
            if not name: continue
            state.current_round.pop(name, None)
            state.on_hold.discard(name)
            self._deal_to_character(state, name, traits)
            dealt_names.append(name)

        if dealt_names:
            await ctx.send(f"Карты розданы для: {', '.join(dealt_names)}")
            await self._show_initiative(ctx, state)

    @commands.command(name='init', aliases=['show'])
    async def show_initiative(self, ctx):
        state = self.get_state(ctx)
        await self._show_initiative(ctx, state)

    @commands.command(name='rd', aliases=['next', 'round'])
    async def new_round(self, ctx, arg: str = ""):
        state = self.get_state(ctx)
        state.round_number += 1
        participants = []
        for name, data in state.current_round.items():
            participants.append((name, data['traits']))
        state.current_round.clear()

        msg_shuffle = ""
        if state.joker_this_round:
            state.shuffle_deck()
            state.joker_this_round = False
            msg_shuffle = " (Джокер был! Колода перетасована)"

        await ctx.send(f"🔔 **Раунд {state.round_number}**{msg_shuffle}")
        for name, traits in participants:
            self._deal_to_character(state, name, traits)
        await self._show_initiative(ctx, state)

    @commands.command(name='card')
    async def draw_new_card(self, ctx, *, name: str):
        """
        Тянет новую карту для персонажа.
        Поддерживает: !card Name !b (потратить фишку)
        """
        state = self.get_state(ctx)

        # Проверка на трату фишки через суффикс
        spend_benny = False
        name = name.strip()
        if re.search(r'\s+!b$', name, re.IGNORECASE):
            spend_benny = True
            name = re.sub(r'\s+!b$', '', name, flags=re.IGNORECASE)
        elif re.search(r'\s+b$', name, re.IGNORECASE):
            spend_benny = True
            name = re.sub(r'\s+b$', '', name, flags=re.IGNORECASE)

        # Парсим имя (на случай Name-q)
        name, _ = InitiativeState.parse_name_and_traits(name)

        if name not in state.current_round:
            await ctx.send(f"Персонаж {name} не найден в инициативе.")
            return

        # Тратим фишку ПЕРЕД действием
        benny_msg = ""
        if spend_benny:
            bennies_cog = self.bot.get_cog("Bennies")
            if bennies_cog:
                success, new_val = bennies_cog.try_spend(ctx.guild.id, ctx.author.id)
                if not success:
                    await ctx.send(f"🚫 **{ctx.author.display_name}**, у вас нет фишек!")
                    return
                benny_msg = f"\n🪙 Фишка потрачена! (Осталось: **{new_val}**)"

        traits = state.current_round[name]['traits']
        new_card = state.draw_card()

        state.current_round[name]['card'] = new_card
        state.current_round[name]['all_cards'] = [new_card]

        await ctx.send(f"{name} тянет новую карту: {state.format_card(new_card)}{benny_msg}")

        if new_card == state.JOKER:
            state.joker_this_round = True

        await self._show_initiative(ctx, state)

    @commands.command(name='drop', aliases=['kill', 'remove'])
    async def drop_character(self, ctx, *, names: str):
        state = self.get_state(ctx)
        tokens = names.split()
        removed = []
        for token in tokens:
            name, _ = InitiativeState.parse_name_and_traits(token)
            if name in state.current_round:
                del state.current_round[name]
                state.on_hold.discard(name)
                removed.append(name)
        if removed:
            await ctx.send(f"Выбыли: {', '.join(removed)}")
            await self._show_initiative(ctx, state)

    @commands.command(name='hold')
    async def hold_action(self, ctx, *, names: str):
        state = self.get_state(ctx)
        tokens = names.split()
        msg = []
        for token in tokens:
            if token.startswith('-'):
                name = token[1:]
                if name in state.on_hold:
                    state.on_hold.discard(name)
                    msg.append(f"🟢 {name} действует")
            else:
                name, _ = InitiativeState.parse_name_and_traits(token)
                if name in state.current_round:
                    if name in state.on_hold:
                        state.on_hold.discard(name)
                        msg.append(f"🟢 {name} выходит с Hold")
                    else:
                        state.on_hold.add(name)
                        msg.append(f"⏸️ {name} встал на Hold")
                else:
                    msg.append(f"❓ {name} нет в списке")
        if msg:
            await ctx.send("\n".join(msg))
            await self._show_initiative(ctx, state)


async def setup(bot):
    await bot.add_cog(Initiative(bot))