from discord.ext import commands
import discord
import random
import re
from config import PREFIX


class Basic(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    def roll_single(self, sides: int, explode: bool = True) -> tuple[int, list[int]]:
        results = []
        total = 0
        while True:
            roll = random.randint(1, sides)
            results.append(roll)
            total += roll
            if not explode or roll < sides:
                break
        return total, results

    def resolve_skill_roll(self, sides: int, modifier: int, wild: bool, explode: bool, check_crit: bool) -> str:
        main_total, main_rolls = self.roll_single(sides, explode)
        wild_total, wild_rolls = 0, []
        if wild:
            wild_total, wild_rolls = self.roll_single(6, True)

        highest = max(main_total, wild_total) if wild else main_total
        highest += modifier

        successes = 1 if highest >= 4 else 0
        raises = (highest - 4) // 4 if highest >= 4 else 0

        main_part = f"[{main_total}; d{sides}]"
        wild_part = f" [{wild_total}; d6]" if wild else ""

        response = f"{main_part}{wild_part}"
        if modifier != 0:
            response += f" {modifier:+d}"
        response += f" = **{highest}**"

        is_snake_eyes = False
        if check_crit:
            if wild:
                if main_rolls[0] == 1 and wild_rolls[0] == 1:
                    is_snake_eyes = True
            elif main_rolls[0] == 1:
                is_snake_eyes = True

        if is_snake_eyes:
            response += " Глаза Змеи!"
        else:
            if explode:
                response += f" (Успехов: {successes}; Подъёмов: {raises})"

        return response

    def roll_damage(self, expr: str) -> tuple[int, str]:
        expr = expr.replace(' ', '').lower()
        
        # Разбиваем выражение на части (3d6, +2, -d4 и т.д.)
        raw_parts = re.split(r'(?=[+-])', expr)
        
        # Если первая часть без знака, добавляем плюс для единообразия
        if raw_parts and raw_parts[0] and raw_parts[0][0] not in '+-':
            raw_parts[0] = '+' + raw_parts[0]
        
        parts = [p for p in raw_parts if p]

        if not parts:
            return 0, "Ошибка: пустое выражение"

        total = 0
        display_parts = []
        title_part = ""

        for i, part in enumerate(parts):
            sign_char = part[0]
            val_part = part[1:]
            sign = -1 if sign_char == '-' else 1

            # Проверяем, является ли часть броском кубиков (e.g., "3d6")
            match = re.match(r'(\d*)d(\d+)', val_part)
            if match:
                count_str, sides_str = match.groups()
                count = int(count_str) if count_str else 1
                sides = int(sides_str)

                rolls = []
                part_sum = 0
                for _ in range(count):
                    die_total, _ = self.roll_single(sides, explode=True)
                    rolls.append(str(die_total))
                    part_sum += die_total
                
                total += sign * part_sum
                roll_str = ' + '.join(rolls)
                
                # Первая часть броска формирует заголовок
                if i == 0:
                    title_part = f"{count}d{sides}:"
                    # Если первый бросок был отрицательным, добавляем минус
                    if sign < 0:
                       display_parts.append(f"-({roll_str})")
                    else:
                       display_parts.append(roll_str)
                else:
                    display_parts.append(f"{sign_char} ({roll_str})")

            # Проверяем, является ли часть числом-модификатором (e.g., "2")
            elif val_part.isdigit():
                mod = int(val_part)
                total += sign * mod
                display_parts.append(f"{sign_char} {mod}")
            else:
                # Если часть не распознана, возвращаем ошибку
                return 0, f"Ошибка: неверная часть в выражении '{part}'"

        final_display = ' '.join(display_parts)
        response = f"{title_part} {final_display} = **{total}** урона"
        return total, response

    async def try_spend_benny(self, ctx) -> tuple[bool, str]:
        """
        Пытается списать фишку.
        Возвращает (Успех, Сообщение)
        """
        bennies_cog = self.bot.get_cog("Bennies")
        if bennies_cog:
            success, new_val = bennies_cog.try_spend(ctx.guild.id, ctx.author.id)
            if success:
                return True, f"\n🪙 Фишка потрачена! (Осталось: **{new_val}**)"
            else:
                return False, f"🚫 **{ctx.author.display_name}**, у вас нет фишек!"
        return True, ""

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot:
            return

        content = message.content.strip()
        spend_benny = False

        # 1. Проверяем префикс "!b "
        if re.match(r'^!b\s+', content, re.IGNORECASE):
            temp_stripped = re.sub(r'^!b\s+', '', content, 1, re.IGNORECASE)

            if not temp_stripped.startswith('!'):
                temp_content = '!' + temp_stripped
            else:
                temp_content = temp_stripped

            if re.match(r'^!(\d+)?([sed])(\d+)', temp_content, re.IGNORECASE) or re.match(r'^!(.+?)!$', temp_content):
                spend_benny = True
                content = temp_content
            else:
                return

        # 2. Проверяем суффикс " !b" или " b"
        elif re.search(r'\s+!b$', content, re.IGNORECASE):
            spend_benny = True
            content = re.sub(r'\s+!b$', '', content, flags=re.IGNORECASE)
        elif re.search(r'\s+b$', content, re.IGNORECASE):
            spend_benny = True
            content = re.sub(r'\s+b$', '', content, flags=re.IGNORECASE)

        # Логика траты фишки ДО броска
        benny_msg = ""
        if spend_benny:
            ctx = await self.bot.get_context(message)
            if ctx.guild:
                success, msg = await self.try_spend_benny(ctx)
                if not success:
                    await message.reply(msg, mention_author=False)
                    return
                benny_msg = msg

        # Навыки: !s8+2 !e10-1 !d6
        skill_match = re.match(r'^!(\d+)?([sed])(\d{1,2})([+-]\d+)?$', content, re.IGNORECASE)
        if skill_match:
            count_str, mode, sides_str, mod_str = skill_match.groups()

            count = int(count_str) if count_str else 1
            if count > 10:
                await message.reply("Слишком много бросков за раз (максимум 10).", mention_author=False)
                return

            sides = int(sides_str)
            if not 2 <= sides <= 100:
                return

            modifier = int(mod_str) if mod_str else 0
            mode = mode.lower()

            if count > 1 and mode == 'd':
                rolls = [random.randint(1, sides) for _ in range(count)]
                total = sum(rolls) + modifier
                rolls_str = ' + '.join(map(str, rolls))
                mod_str_display = f" {modifier:+d}" if modifier != 0 else ""
                response_text = f"{count}d{sides}: ({rolls_str}){mod_str_display} = **{total}**"
                await message.reply(response_text + benny_msg, mention_author=False)
                return

            wild = (mode == 's')
            explode = (mode != 'd')
            check_crit = (mode != 'd')

            results = []
            for _ in range(count):
                res_str = self.resolve_skill_roll(sides, modifier, wild, explode, check_crit)
                results.append(res_str)

            response_text = "\n".join(results) + benny_msg
            await message.reply(response_text, mention_author=False)
            return

        # Урон: !2d6+d4+2!
        damage_match = re.match(r'^!(.+?)!$', content)
        if damage_match:
            expr = damage_match.group(1)
            if len(expr) > 50:
                return
            _, response = self.roll_damage(expr)
            response += benny_msg
            await message.reply(response, mention_author=False)
            return


async def setup(bot):
    await bot.add_cog(Basic(bot))