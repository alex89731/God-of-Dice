from discord.ext import commands
import discord
import re


class Bennies(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        # Структура: {guild_id: {user_id: count}}
        self.chips = {}
        self.default_chips = 3

    def get_user_chips(self, guild_id, user_id):
        if guild_id not in self.chips:
            self.chips[guild_id] = {}

        if user_id not in self.chips[guild_id]:
            self.chips[guild_id][user_id] = self.default_chips

        return self.chips[guild_id][user_id]

    def set_user_chips(self, guild_id, user_id, amount):
        if guild_id not in self.chips:
            self.chips[guild_id] = {}
        # Защита от отрицательных значений
        self.chips[guild_id][user_id] = max(0, amount)

    def modify_user_chips(self, guild_id, user_id, amount):
        """Изменяет количество фишек. Возвращает новое значение."""
        current = self.get_user_chips(guild_id, user_id)
        new_amount = max(0, current + amount)  # Не даем уйти в минус
        self.chips[guild_id][user_id] = new_amount
        return new_amount

    def try_spend(self, guild_id, user_id):
        """
        Пытается потратить 1 фишку.
        Возвращает (Успех: bool, Новое количество: int)
        """
        current = self.get_user_chips(guild_id, user_id)
        if current <= 0:
            return False, current

        self.chips[guild_id][user_id] = current - 1
        return True, current - 1

    @commands.group(name='b', invoke_without_command=True)
    async def benny(self, ctx, *, args: str = ""):
        """
        Управление фишками.
        !b - показать свои фишки
        !b list - то же самое
        !b reset - сброс всем до 3
        !b +1 / !b -1 - добавить/убрать себе
        !b @user +1 - добавить/убрать другому
        !b card Name - потратить фишку и выполнить команду card
        """
        args = args.strip()

        # 1. Если аргументов нет или "list" -> показываем баланс
        if not args or args == "list":
            count = self.get_user_chips(ctx.guild.id, ctx.author.id)
            await ctx.send(f"🪙 У **{ctx.author.display_name}** фишек: **{count}**")
            return

        # 2. Проверка на кубики
        check_arg = args
        if not check_arg.startswith('!'):
            check_arg = '!' + check_arg

        if re.match(r'^!(\d+)?([sed])(\d+)', check_arg, re.IGNORECASE) or re.match(r'^!(.+?)!$', check_arg):
            return  # Работа для basic.py

        # 3. Если аргумент начинается с +/- (математика для себя)
        match_math = re.match(r'^([+-]\d+)$', args)
        if match_math:
            amount = int(match_math.group(1))
            new_val = self.modify_user_chips(ctx.guild.id, ctx.author.id, amount)
            await ctx.send(f"Фишки изменены. У **{ctx.author.display_name}**: **{new_val}**")
            return

        # 4. Работа с другим пользователем (меншн)
        if ctx.message.mentions:
            target = ctx.message.mentions[0]
            match_amount = re.search(r'([+-]\d+)', args)
            if match_amount:
                amount = int(match_amount.group(1))
                new_val = self.modify_user_chips(ctx.guild.id, target.id, amount)
                await ctx.send(f"Фишки изменены. У **{target.display_name}**: **{new_val}**")
                return

        # 5. Проксирование команд (например, !b card Name)
        split_args = args.split(' ', 1)
        cmd_name = split_args[0]
        cmd_rest = split_args[1] if len(split_args) > 1 else ""

        if cmd_name.startswith('!'):
            cmd_name = cmd_name[1:]

        command = self.bot.get_command(cmd_name)
        if command:
            # Пытаемся потратить фишку
            success, new_val = self.try_spend(ctx.guild.id, ctx.author.id)

            if not success:
                await ctx.send(f"🚫 **{ctx.author.display_name}**, у вас нет фишек!")
                return

            await ctx.send(f"🪙 **{ctx.author.display_name}** тратит фишку! (Осталось: {new_val})")

            # Умный вызов команды: определяем имя аргумента
            params = command.clean_params
            kwargs = {}

            # Пробуем найти подходящий аргумент (name или names, или любой первый строковый)
            if 'name' in params:
                kwargs['name'] = cmd_rest
            elif 'names' in params:
                kwargs['names'] = cmd_rest
            elif params:
                # Если параметр называется иначе (например, arg), берем имя первого параметра
                first_param_name = list(params.keys())[0]
                kwargs[first_param_name] = cmd_rest

            try:
                await ctx.invoke(command, **kwargs)
            except Exception as e:
                await ctx.send(f"Ошибка при выполнении команды через !b: {e}")
            return

        await ctx.send("Непонятная команда. Используйте `!b list`, `!b reset` или `!b [команда]`")

    @benny.command(name='reset')
    async def reset_chips(self, ctx):
        """Сброс фишек у всех до 3"""
        self.chips[ctx.guild.id] = {}
        await ctx.send("♻️ Все фишки сброшены! У всех теперь по **3**.")


async def setup(bot):
    await bot.add_cog(Bennies(bot))