"""测试嵌套函数的圈复杂度计算"""

def outer_function(x, y):
    """外层函数"""
    result = 0
    if x > 0:
        result += 1
    if y > 0:
        result += 1

    def inner_function(a, b):
        """内层函数 - 应该独立计算复杂度"""
        inner_result = 0
        if a > 0:
            inner_result += 1
        if b > 0:
            inner_result += 1
        if a + b > 10:
            inner_result += 1
        return inner_result

    def another_inner(z):
        """另一个内层函数"""
        if z > 100:
            return 1
        return 0

    result += inner_function(x, y)
    result += another_inner(x)
    return result


def simple_function(a, b, c, d, e, f):
    """简单函数"""
    return a + b + c + d + e + f
