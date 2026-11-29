from database_manager import sum_by_category

print("开始测试聚合模块（优先 C++，未编译时自动回退 Python）...")
amounts = [25.0, 18.5, 42.0, 9.9]
total = sum(amounts)
print(f"测试1 - 总额: {total} (预期: 95.4)")

categories = ["餐饮", "交通", "餐饮", "购物"]
cat_amounts = [25.0, 15.0, 30.0, 100.0]
summary = sum_by_category(categories, cat_amounts)
print(f"测试2 - 分类汇总: {summary}")
print("测试完成！")