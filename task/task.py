# text = input("enter text: ").split()
# max_word = len(max(text, key=len))
# print(max_word)

# text = input("enter text: ").split()
# res = text[0]
# for i in range(1, len(text)):
#     if text[i] > res:
#         res = text[i]
# print(len(res))

# ==================================================

# def eng_kop_takror(royxat):
#     if not royxat:
#         return None
#     count = {}
#     for i in royxat:
#         if i in count:
#             count[i] += 1
#         else:
#             count[i] = 1
#
#     max_element = royxat[0]
#     for k, v in count.items():
#         if v > count[max_element]:
#             max_element = k
#     return max_element
#
#
# numbers = [1, 1, 1, 2, 3, 4, 5]
# print(eng_kop_takror(numbers))
# ========================================================

# text = "Salom Bolalar hayr Bolalar".split()
# res = sorted(text)
# s = " ".join(res)
# print(s)

# text = "Salom"
# print(text[::-1])

# text = "Salom"
# revers = ''.join(reversed(text))
# print(revers)

# text = "Salom"
# revers = ""
# for letter in text:
#     revers = letter + revers
# print(revers)

# text = "Salom"
# revers_list = []
# for char in text:
#     revers_list.insert(0, char)
# revers = ''.join(revers_list)
# print(revers)
# ================================================

# text = "Assalomu alaykum"
# unlilar = "aeiou"
# count = 0
#
# for harf in text.lower():
#     if harf in unlilar:
#         count += 1
#
# print(count)


# text = "Assalomu alaykum"
# unlilar = "aeiou"
#
# count = len([char for char in text.lower() if char in unlilar])
# print(count)


# text = "Assalomu alaykum"
# unlilar = "aeiou"
# text_lower = text.lower()
#
# count = sum(text_lower.count(char) for char in unlilar)
# print(count)

# text = "Assalomu alaykum"
# unlilar = {'a', 'e', 'i', 'o', 'u'}
# count = 0
#
# for char in text.lower():
#     if char in unlilar:
#         count += 1
# print(count)

# =======================================================
# num = [3, 5, 1, 8, 2]
# max = num[0]
#
# for n in num:
#     if max < n:
#         max = n
# print(max)
#
# def top_eng_katta(lst):
#     if len(lst) == 1:
#         return lst[0]
#
#     birinchi = lst[0]
#     qolgani = top_eng_katta(lst[1:])
#
#     return birinchi if birinchi > qolgani else qolgani
#
# numbers = [3, 5, 1, 8, 2]
# print(top_eng_katta(numbers))

# sonlar = input("Butun sonlarni kiriting (vergul bilan ajratilgan): ")
# numbers = [int(x.strip()) for x in sonlar.split(',')]
#
# # Eng kattasini topish
# eng_katta = numbers[0]
# for son in numbers:
#     if son > eng_katta:
#         eng_katta = son
#
# print(f"Eng katta son: {eng_katta}")

